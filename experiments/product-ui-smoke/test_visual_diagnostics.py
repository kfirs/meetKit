import unittest
from visual_diagnostics import safe_lines
class Diagnostics(unittest.TestCase):
 def test_bounded_finite(self):
  good=['PRODUCT_UI_CHILD:BEGIN','PRODUCT_UI_CHILD:BOOT','PRODUCT_UI_CHILD:SETUP_INSTALL_VERIFY','PRODUCT_UI_CHILD:HOLD_VISUAL_SMOKE','PRODUCT_UI_CHILD:HOLD_INSTALL_HASH_MISMATCH','PRODUCT_UI_CHILD:VISUAL_PIPELINE:TIMEOUT','PRODUCT_UI_PREFLIGHT:FRESHNESS:HOLD','PRODUCT_UI_VISUAL_PHASE:INIT_OUTPUT:BEGIN','PRODUCT_UI_VISUAL_PHASE_HOLD:INIT_OUTPUT:OUTPUT_PATH','PRODUCT_UI_VISUAL_PHASE_HOLD:OPEN_TOUCH:OBSERVED_TOUCH','PRODUCT_UI_VISUAL_RECEIPT:HOLD','PRODUCT_UI_STAGE:CLEANUP:PASS']
  bad=['raw /home/user/private','PRODUCT_UI_VISUAL_PHASE_HOLD:OPEN_TOUCH:private value','PRODUCT_UI_CHILD:HOLD_PASSWORD','PRODUCT_UI_STAGE:PREFLIGHT:HOLD extra','prefix PRODUCT_UI_CHILD:BOOT','<hierarchy>secret</hierarchy>','PRODUCT_UI_VISUAL_IMAGE:idle-capture:720:1280:token']
  self.assertEqual(safe_lines('\n'.join(good+bad)),tuple(good));self.assertEqual(len(safe_lines('\n'.join(good*40))),100)
if __name__=='__main__':unittest.main()
