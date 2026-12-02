import unittest
from network_discovery import parse_probe_reply, parse_avahi, merge_rows, probe, smb_uri

class DiscoveryTests(unittest.TestCase):
    def reply(self, mid="urn:uuid:test", types="pub:Computer wsdp:Device"):
        return f"""<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"
 xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing"
 xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery">
 <s:Header><a:RelatesTo>{mid}</a:RelatesTo></s:Header>
 <s:Body><d:ProbeMatches><d:ProbeMatch><d:Types>{types}</d:Types>
 </d:ProbeMatch></d:ProbeMatches></s:Body></s:Envelope>""".encode()
    def test_wsd_match(self):
        row=parse_probe_reply(self.reply(),"192.168.1.20",{"urn:uuid:test"})
        self.assertEqual(row["location"],"smb://192.168.1.20/")
        self.assertEqual(row["network_group"],"Computers")
    def test_wsd_reject(self):
        self.assertIsNone(parse_probe_reply(self.reply("wrong"),"192.168.1.20",{"urn:uuid:test"}))
        self.assertIsNone(parse_probe_reply(self.reply(types="pub:Printer"),"192.168.1.20",{"urn:uuid:test"}))
        self.assertIsNone(parse_probe_reply(b"<broken", "192.168.1.20",{"urn:uuid:test"}))
    def test_mdns_merge(self):
        row=parse_avahi(r"=;eth0;IPv4;QNAP\032NAS;_smb._tcp;local;qnap.local;192.168.1.20;445;")[0]
        self.assertEqual(row["name"],"QNAP NAS")
        self.assertEqual(row["network_group"],"Network storage")
        wsd=parse_probe_reply(self.reply(),"192.168.1.20",{"urn:uuid:test"})
        self.assertEqual(merge_rows([wsd,row]),[row])
    def test_probe(self):
        self.assertIn(b"pub:Computer",probe("urn:uuid:test"))
        self.assertEqual(smb_uri("::1"),"smb://[::1]/")
        self.assertIsNone(smb_uri("host/path"))
if __name__=="__main__": unittest.main()
