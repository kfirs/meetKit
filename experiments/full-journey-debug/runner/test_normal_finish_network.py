import unittest
from normal_finish_network import verify_control_socket, Hold
class Network(unittest.TestCase):
    def row(self,port=5554,v6=False,pid=9876,peer=None):
        return f'LISTEN 0 10 {"[::1]" if v6 else "127.0.0.1"}:{port} {peer if peer is not None else "[::]:*" if v6 else "0.0.0.0:*"} users:(("qemu",pid={pid},fd=7))'
    def test_both_same_pid(self):
        for p in (5554,5555):self.assertEqual(verify_control_socket(self.row(p)+"\n"+self.row(p,v6=True),9876,p),f"127.0.0.1:{p},[::1]:{p}")
    def test_single_family(self):
        for p in (5554,5555):self.assertEqual(verify_control_socket(self.row(p,v6=True),9876,p),f"[::1]:{p}")
    def test_reject(self):
        for p in (5554,5555):
            row=self.row(p)
            for bad in ("",row+"\n"+row,row+"\n"+self.row(p,v6=True,pid=11),row.replace("127.0.0.1","0.0.0.0"),self.row(p,peer="MALFORMED"),self.row(p,v6=True,peer="0.0.0.0:*")):
                with self.subTest(port=p),self.assertRaises(Hold):verify_control_socket(bad,9876,p)
    def test_grpc_not_admitted(self):
        with self.assertRaises(Hold):verify_control_socket(self.row(8554),9876,8554)
if __name__=="__main__":unittest.main()
