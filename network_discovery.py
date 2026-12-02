"""Local-link discovery for WinXplorer. No subnet scanning or credential probing."""
import ipaddress
import json
import re
import select
import socket
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlsplit

DISCOVERY="http://schemas.xmlsoap.org/ws/2005/04/discovery"
ADDRESSING="http://schemas.xmlsoap.org/ws/2004/08/addressing"
MULTICAST=("239.255.255.250",3702)

def smb_uri(host):
    try:
        ip=ipaddress.ip_address(host)
        host=f"[{ip}]" if ip.version==6 else str(ip)
    except ValueError:
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+",host): return None
    return "smb://"+host+"/"

def probe(message_id):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"
 xmlns:a="{ADDRESSING}" xmlns:d="{DISCOVERY}"
 xmlns:pub="http://schemas.microsoft.com/windows/pub/2005/07">
<s:Header><a:MessageID>{message_id}</a:MessageID>
<a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To>
<a:Action>{DISCOVERY}/Probe</a:Action>
<a:ReplyTo><a:Address>{ADDRESSING}/role/anonymous</a:Address></a:ReplyTo>
</s:Header><s:Body><d:Probe><d:Types>pub:Computer</d:Types></d:Probe></s:Body></s:Envelope>""".encode()

def parse_probe_reply(packet,peer,ids):
    # Do not follow advertised URLs or trust uncorrelated discovery replies.
    if len(packet)>65507 or b"<!DOCTYPE" in packet.upper() or b"<!ENTITY" in packet.upper(): return None
    try: root=ET.fromstring(packet)
    except ET.ParseError: return None
    if root.findtext(".//{"+ADDRESSING+"}RelatesTo") not in ids: return None
    if not root.findall(".//{"+DISCOVERY+"}ProbeMatch"): return None
    if not any("Computer" in (e.text or "").split(":")[-1].split() for e in root.findall(".//{"+DISCOVERY+"}Types")):
        return None
    location=smb_uri(peer)
    if not location: return None
    return dict(name=peer,location=location,directory=True,kind="Computer",
                icon="computer",size="WS-Discovery",network_group="Computers",address=peer,source="wsd")

def local_ipv4():
    try:
        p=subprocess.run(["ip","-j","address","show","up"],capture_output=True,text=True,check=True,timeout=3)
        interfaces=json.loads(p.stdout)
        return list(dict.fromkeys(a["local"] for interface in interfaces
            if "LOOPBACK" not in interface.get("flags",[]) and "MULTICAST" in interface.get("flags",[])
            for a in interface.get("addr_info",[]) if a.get("family")=="inet" and a.get("local")))
    except (OSError,ValueError,subprocess.SubprocessError): return []

def discover_wsd(seconds=3.0):
    sockets=[]; rows={}; ids=set()
    try:
        for address in local_ipv4()[:16] or ["0.0.0.0"]:
            s=None
            try:
                s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
                s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_TTL,1)
                if address!="0.0.0.0": s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_IF,socket.inet_aton(address))
                s.bind((address,0)); s.setblocking(False)
                mid="urn:uuid:"+str(uuid.uuid4()); ids.add(mid)
                s.sendto(probe(mid),MULTICAST)
                sockets.append(s)
            except OSError:
                if s is not None: s.close()
        deadline=time.monotonic()+seconds
        while sockets and time.monotonic()<deadline:
            ready,_,_=select.select(sockets,[],[],max(0,deadline-time.monotonic()))
            for s in ready:
                try:
                    data,peer=s.recvfrom(65507)
                    row=parse_probe_reply(data,peer[0],ids)
                    if row: rows[row["address"]]=row
                except OSError: continue
                if len(rows)>=256: return list(rows.values())
    finally:
        for s in sockets: s.close()
    return list(rows.values())

def unescape_avahi(value):
    return re.sub(r"\\([0-9]{3})",lambda m:chr(int(m.group(1))) if int(m.group(1))<256 else m.group(0),value)

def parse_avahi(output):
    rows=[]
    for line in output.splitlines():
        fields=line.split(";")
        if len(fields)<9 or fields[0]!="=" or fields[2]!="IPv4" or fields[4]!="_smb._tcp": continue
        name=unescape_avahi(fields[3])
        host=unescape_avahi(fields[6]).rstrip(".")
        addr=fields[7]
        if fields[8]!="445": continue
        try: ipaddress.IPv4Address(addr)
        except ValueError: continue
        location=smb_uri(host) or smb_uri(addr)
        if not location: continue
        storage=any(word in (name+" "+host).casefold() for word in ("nas","qnap","synology","truenas"))
        rows.append(dict(name=name or host,location=location,directory=True,
            kind="Network storage" if storage else "SMB file server",
            icon="network-storage" if storage else "computer",size=host,
            network_group="Network storage" if storage else "Computers",
            address=addr,source="mdns"))
    return rows

def discover_mdns():
    try:
        p=subprocess.run(["avahi-browse","-r","-t","-p","_smb._tcp"],
            capture_output=True,text=True,timeout=6)
        return parse_avahi(p.stdout)
    except subprocess.TimeoutExpired as e:
        data=e.stdout or b""
        return parse_avahi(data.decode(errors="replace") if isinstance(data,bytes) else data)
    except OSError: return []

def merge_rows(rows):
    out=[]; addresses=set(); locations=set()
    # Prefer named DNS-SD records over IP-only WSD records.
    for row in sorted(rows,key=lambda r:{"mdns":0,"gio":1,"wsd":2}.get(r.get("source"),3)):
        loc=row["location"].rstrip("/").casefold()
        address=row.get("address")
        if loc in locations or (address and address in addresses): continue
        locations.add(loc)
        if address: addresses.add(address)
        out.append(row)
    return sorted(out,key=lambda r:(r.get("network_group","Other network locations"),r["name"].casefold()))
