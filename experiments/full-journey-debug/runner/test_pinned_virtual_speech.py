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
 def test_console_dual_exact_owned_only(self):
  v4='LISTEN 0 128 127.0.0.1:5554 0.0.0.0:* users:(("qemu-system-x86",pid=123,fd=8))'
  v6='LISTEN 0 128 [::1]:5554 [::]:* users:(("qemu-system-x86",pid=123,fd=9))'
  for raw,counts,selected in ((v4,'V4_1:V6_0','127.0.0.1:5554'),(v6,'V4_0:V6_1','[::1]:5554'),(v4+'\n'+v6,'V4_1:V6_1','127.0.0.1:5554,[::1]:5554'),(v6+'\n'+v4,'V4_1:V6_1','127.0.0.1:5554,[::1]:5554')):
   self.assertEqual(dual_listener_observation(raw,123,5554),('HOST_CONSOLE_LISTENERS:'+counts+':OTHER_0:OWNER_MATCH',None,selected))
   self.assertEqual(verify_fixed_listener(raw,123,5554),selected)
  cases=((v4+'\n'+v4,'DUPLICATE'),(v6+'\n'+v6,'DUPLICATE'),(v4+'\n'+v6+'\n'+v4,'DUPLICATE'),(v4+'\n'+v6.replace('[::1]','[::]'),'LOOPBACK'),(v4.replace('127.0.0.1','0.0.0.0'),'LOOPBACK'),(v4.replace('127.0.0.1','127.0.0.2'),'LOOPBACK'),(v6.replace('[::1]','[fe80::1]'),'LOOPBACK'),(v4+'\n'+v6.replace('pid=123','pid=124'),'OWNER'),(v4.replace(',fd=8))',',fd=8),("other",pid=123,fd=9))'),'OWNER'),(v4.replace('users:','fake:'),'OWNER'),(v4+' extra','OWNER'),(v4.replace('LISTEN','ESTAB'),'LOOPBACK'),(v4.replace('0.0.0.0:*','malformed-peer'),'LOOPBACK'),(v4.replace('0.0.0.0:*','[::]:*'),'LOOPBACK'),(v6.replace('[::]:*','0.0.0.0:*'),'LOOPBACK'),(v6.replace('[::]:*','*:*'),'LOOPBACK'),(v4.replace('0.0.0.0:*','192.0.2.1:1234'),'LOOPBACK'),(v4.replace('0.0.0.0:*','127.0.0.1:*'),'LOOPBACK'),(v6.replace('[::]:*','[::]:0'),'LOOPBACK'),('', 'ABSENT'))
  for raw,code in cases:
   with self.subTest(code=code,raw=raw):
    receipt,hold,selected=dual_listener_observation(raw,123,5554)
    self.assertEqual(hold,'CONSOLE_LISTENER_'+code);self.assertIsNone(selected)
    self.assertRegex(receipt,r'^HOST_CONSOLE_LISTENERS:V4_(0|1|2|MANY):V6_(0|1|2|MANY):OTHER_(0|1|2|MANY):OWNER_(NONE|MATCH|FOREIGN|INVALID)$')
    with self.assertRaisesRegex(Hold,'CONSOLE_LISTENER_'+code):verify_fixed_listener(raw,123,5554)
  for port in (8554,):
   with self.assertRaisesRegex(Hold,LISTENER_PREFIX[port]+'_LISTENER_DUPLICATE'):
    verify_fixed_listener((v4+'\n'+v6).replace('5554',str(port)),123,port)
 def test_adb_dual_exact_owned_only(self):
  v4='LISTEN 0 128 127.0.0.1:5555 0.0.0.0:* users:(("qemu-system-x86",pid=123,fd=8))'
  v6='LISTEN 0 128 [::1]:5555 [::]:* users:(("qemu-system-x86",pid=123,fd=9))'
  for raw,counts,selected in ((v4,'V4_1:V6_0','127.0.0.1:5555'),(v6,'V4_0:V6_1','[::1]:5555'),(v4+'\n'+v6,'V4_1:V6_1','127.0.0.1:5555,[::1]:5555'),(v6+'\n'+v4,'V4_1:V6_1','127.0.0.1:5555,[::1]:5555')):
   self.assertEqual(dual_listener_observation(raw,123,5555),('HOST_ADB_LISTENERS:'+counts+':OTHER_0:OWNER_MATCH',None,selected))
   self.assertEqual(verify_fixed_listener(raw,123,5555),selected)
  cases=((v4+'\n'+v4,'DUPLICATE'),(v6+'\n'+v6,'DUPLICATE'),(v4+'\n'+v6+'\n'+v4,'DUPLICATE'),(v4+'\n'+v6.replace('[::1]','[::]'),'LOOPBACK'),(v4.replace('127.0.0.1','0.0.0.0'),'LOOPBACK'),(v4.replace('127.0.0.1','127.0.0.2'),'LOOPBACK'),(v6.replace('[::1]','[fe80::1]'),'LOOPBACK'),(v4+'\n'+v6.replace('pid=123','pid=124'),'OWNER'),(v4.replace(',fd=8))',',fd=8),("other",pid=123,fd=9))'),'OWNER'),(v4.replace('users:','fake:'),'OWNER'),(v4+' extra','OWNER'),(v4.replace('LISTEN','ESTAB'),'LOOPBACK'),(v4.replace('0.0.0.0:*','malformed-peer'),'LOOPBACK'),(v4.replace('0.0.0.0:*','[::]:*'),'LOOPBACK'),(v6.replace('[::]:*','0.0.0.0:*'),'LOOPBACK'),(v6.replace('[::]:*','*:*'),'LOOPBACK'),(v4.replace('0.0.0.0:*','192.0.2.1:1234'),'LOOPBACK'),(v4.replace('0.0.0.0:*','127.0.0.1:*'),'LOOPBACK'),(v6.replace('[::]:*','[::]:0'),'LOOPBACK'),('', 'ABSENT'))
  for raw,code in cases:
   with self.subTest(code=code,raw=raw):
    receipt,hold,selected=dual_listener_observation(raw,123,5555)
    self.assertEqual(hold,'ADB_LISTENER_'+code);self.assertIsNone(selected)
    self.assertRegex(receipt,r'^HOST_ADB_LISTENERS:V4_(0|1|2|MANY):V6_(0|1|2|MANY):OTHER_(0|1|2|MANY):OWNER_(NONE|MATCH|FOREIGN|INVALID)$')
    with self.assertRaisesRegex(Hold,'ADB_LISTENER_'+code):verify_fixed_listener(raw,123,5555)
  for port in (8554,):
   with self.assertRaisesRegex(Hold,LISTENER_PREFIX[port]+'_LISTENER_DUPLICATE'):
    verify_fixed_listener((v4+'\n'+v6).replace('5555',str(port)),123,port)
 def test_endpoint_change_rejected_before_rpc(self):
  class Fake:
   __version__='1.76.0'
   def insecure_channel(self,*_a,**_k):raise AssertionError('must not connect')
  obj=SpeechInjection(Fake(),'x'*40,lambda:'127.0.0.1:8554',bytes(14*RATE*2),'[::1]:8554')
  self.assertRaises(Hold,obj._connect)
if __name__=='__main__':unittest.main()
