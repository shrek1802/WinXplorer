import os
import tempfile
import unittest
from pathlib import Path
from local_listing import scan_local

class LocalListingTests(unittest.TestCase):
    def test_files_and_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"Folder").mkdir()
            (root/"hello world.txt").write_text("hello")
            (root/"Folder"/"nested.txt").touch()
            (root/"link").symlink_to(root/"Folder",target_is_directory=True)
            rows={r["name"]:r for r in scan_local(tmp)}
            self.assertEqual(set(rows),{"Folder","hello world.txt","link"})
            self.assertTrue(rows["Folder"]["directory"])
            self.assertTrue(rows["link"]["directory"])
            self.assertEqual(rows["hello world.txt"]["size_bytes"],5)
            self.assertIn("hello%20world.txt",rows["hello world.txt"]["location"])
    def test_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp,"file").touch()
            self.assertEqual(scan_local(tmp,lambda:True),[])
    def test_large_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(2000): Path(tmp,f"file-{i}.txt").touch()
            self.assertEqual(len(scan_local(tmp)),2000)
if __name__=="__main__": unittest.main()
