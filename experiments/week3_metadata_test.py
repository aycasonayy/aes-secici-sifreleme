import copy
import tempfile
import unittest
from pathlib import Path
from src.metadata import validate_metadata, save_metadata, load_metadata

BASE={'version':1,'kdf':{'algorithm':'PBKDF2-HMAC-SHA256','iterations':600000,'salt':'aa'*16,'key_check':'bb'*32},'image_shape':[100,200,3],'regions':[{'id':1,'label':'face','box':[5,10,30,40],'nonce':'cc'*12,'tag':'dd'*16}],'image_hmac':'ee'*32}
class MetadataTests(unittest.TestCase):
 def test_valid(self): self.assertTrue(validate_metadata(BASE))
 def test_roundtrip(self):
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder)/'photo.png'; out=save_metadata(BASE,p)
   self.assertTrue(out.exists()); self.assertEqual(BASE,load_metadata(p))
 def test_no_password(self):
  data=copy.deepcopy(BASE); data['password']='secret'
  with self.assertRaises(ValueError): validate_metadata(data)
 def test_bad_nonce(self):
  data=copy.deepcopy(BASE); data['regions'][0]['nonce']='short'
  with self.assertRaises(ValueError): validate_metadata(data)
 def test_bad_box(self):
  data=copy.deepcopy(BASE); data['regions'][0]['box']=[150,10,80,20]
  with self.assertRaises(ValueError): validate_metadata(data)
 def test_missing_field(self):
  data=copy.deepcopy(BASE); del data['kdf']
  with self.assertRaises(ValueError): validate_metadata(data)
 def test_invalid_json(self):
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder)/'a.meta.json'; p.write_text('{',encoding='utf-8')
   with self.assertRaises(ValueError): load_metadata(p)
 def test_duplicate_region_ids(self):
  data=copy.deepcopy(BASE); data['regions'].append(copy.deepcopy(data['regions'][0]))
  with self.assertRaises(ValueError): validate_metadata(data)
 def test_secret_nested(self):
  data=copy.deepcopy(BASE); data['kdf']['mac_key']='abc'
  with self.assertRaises(ValueError): validate_metadata(data)
 def test_invalid_hmac(self):
  data=copy.deepcopy(BASE); data['image_hmac']='aa'
  with self.assertRaises(ValueError): validate_metadata(data)
if __name__=='__main__':unittest.main(verbosity=2)
