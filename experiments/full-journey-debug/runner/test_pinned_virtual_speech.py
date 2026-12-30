import unittest
from pinned_virtual_speech import *
class Tests(unittest.TestCase):
 def test_valid_scope(self): self.assertTrue(verify_grpc_argv(['emulator','-grpc-use-token']))
 def test_no_token(self): self.assertRaises(Hold,verify_grpc_argv,['emulator'])
 def test_other_port(self): self.assertRaises(Hold,verify_grpc_argv,['emulator','-grpc',str(PORT),'-grpc-use-token'])
 def test_explicit_default_ports_rejected(self):
  for flag in ('-port','-ports','-port=5554','-ports=5554,5555'):
   self.assertRaises(Hold,verify_grpc_argv,['emulator',flag,'-grpc-use-token'])
 def test_override(self): self.assertRaises(Hold,verify_grpc_argv,['emulator','-grpc-use-token','-allow-host-audio'])
 def test_extra_flag(self): self.assertRaises(Hold,verify_grpc_argv,['emulator','-grpc-use-token','-grpc-tls-key','x'])
 def test_exact_format_and_chunks(self): self.assertEqual(FORMAT,b'\x08\xc4\xd8\x02\x18\x01'); self.assertEqual(packet(b'\x00\x00',True),b'\x0a\x06'+FORMAT+b'\x1a\x02\x00\x00');self.assertEqual(packet(b'\x00\x00'),b'\x1a\x02\x00\x00')
 def test_bad_chunks(self): self.assertRaises(Hold,packet,b'x');self.assertRaises(Hold,packet,bytes(CHUNK+2))
 def test_host_mic(self):verify_state(b'');verify_state(b'\x08\x00');self.assertRaises(Hold,verify_state,b'\x08\x01');self.assertRaises(Hold,verify_state,b'\x10\x00')
 def test_listener_scope(self):
  v4='LISTEN 0 128 127.0.0.1:8554 0.0.0.0:* users:(("qemu",pid=123,fd=8))'; v6=v4.replace('127.0.0.1:8554','[::1]:8554')
  self.assertEqual(verify_listener_receipt(v4,123),'127.0.0.1:8554');self.assertEqual(verify_listener_receipt(v6,123),'[::1]:8554')
  self.assertRaises(Hold,verify_listener_receipt,v6.replace('[::1]','[::]'),123)
  self.assertRaises(Hold,verify_listener_receipt,v4+'\n'+v6,123)
  self.assertRaises(Hold,verify_listener_receipt,v6.replace('8554','8555'),123)
  self.assertRaises(Hold,verify_listener_receipt,'LISTEN 0 128 0.0.0.0:8554 0.0.0.0:* users:(("qemu",pid=123,fd=8))',123)
  self.assertRaises(Hold,verify_listener_receipt,'LISTEN 0 128 127.0.0.1:8554 0.0.0.0:* users:(("qemu",pid=456,fd=8))',123)
  self.assertRaises(Hold,verify_listener_receipt,'LISTEN 0 128 127.0.0.1:8554 0.0.0.0:* users:(("qemu",pid=123,fd=8),("other",pid=456,fd=9))',123)
  self.assertRaises(Hold,verify_listener_receipt,'',123)
 def test_endpoint_change_rejected_before_rpc(self):
  class Fake:
   __version__='1.76.0'
   def insecure_channel(self,*_a,**_k):raise AssertionError('must not connect')
  obj=SpeechInjection(Fake(),'x'*40,lambda:'127.0.0.1:8554',bytes(14*RATE*2),'[::1]:8554')
  self.assertRaises(Hold,obj._connect)
if __name__=='__main__':unittest.main()
