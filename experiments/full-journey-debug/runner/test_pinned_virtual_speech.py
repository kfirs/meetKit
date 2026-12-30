import unittest
from pinned_virtual_speech import *
class Tests(unittest.TestCase):
 def test_valid_scope(self): self.assertTrue(verify_grpc_argv(['emulator','-grpc',str(PORT),'-grpc-use-token']))
 def test_no_token(self): self.assertRaises(Hold,verify_grpc_argv,['emulator','-grpc',str(PORT)])
 def test_other_port(self): self.assertRaises(Hold,verify_grpc_argv,['emulator','-grpc','443','-grpc-use-token'])
 def test_override(self): self.assertRaises(Hold,verify_grpc_argv,['emulator','-grpc',str(PORT),'-grpc-use-token','-allow-host-audio'])
 def test_extra_flag(self): self.assertRaises(Hold,verify_grpc_argv,['emulator','-grpc',str(PORT),'-grpc-use-token','-grpc-tls-key','x'])
 def test_exact_format_and_chunks(self): self.assertEqual(FORMAT,b'\x08\xc4\xd8\x02\x18\x01'); self.assertEqual(packet(b'\x00\x00',True),b'\x0a\x06'+FORMAT+b'\x1a\x02\x00\x00');self.assertEqual(packet(b'\x00\x00'),b'\x1a\x02\x00\x00')
 def test_bad_chunks(self): self.assertRaises(Hold,packet,b'x');self.assertRaises(Hold,packet,bytes(CHUNK+2))
 def test_host_mic(self):verify_state(b'');verify_state(b'\x08\x00');self.assertRaises(Hold,verify_state,b'\x08\x01');self.assertRaises(Hold,verify_state,b'\x10\x00')
 def test_listener_scope(self):
  self.assertTrue(verify_listener_receipt('LISTEN 0 128 127.0.0.1:8554 0.0.0.0:* users:(("qemu",pid=123,fd=8))',123))
  self.assertRaises(Hold,verify_listener_receipt,'LISTEN 0 128 0.0.0.0:8554 0.0.0.0:* users:(("qemu",pid=123,fd=8))',123)
  self.assertRaises(Hold,verify_listener_receipt,'LISTEN 0 128 127.0.0.1:8554 0.0.0.0:* users:(("qemu",pid=456,fd=8))',123)
  self.assertRaises(Hold,verify_listener_receipt,'LISTEN 0 128 127.0.0.1:8554 0.0.0.0:* users:(("qemu",pid=123,fd=8),("other",pid=456,fd=9))',123)
  self.assertRaises(Hold,verify_listener_receipt,'',123)
if __name__=='__main__':unittest.main()
