import math,unittest
from positive_speech_receipt import *
class T(unittest.TestCase):
 def test_same_with_silence(self):
  r=[abs(math.sin(i*.13))*200+abs(math.cos(i*.8))*120 for i in range(160)]; self.assertGreater(correlate(r,[0]*20+r+[0]*11),.999)
 def test_zero_not_positive(self):
  r=[abs(math.sin(i*.13))*200 for i in range(160)];self.assertEqual(correlate(r,[0]*180),-1)
 def test_length_hold(self):self.assertRaises(Hold,correlate,[1]*139,[1]*200)
if __name__=='__main__':unittest.main()
