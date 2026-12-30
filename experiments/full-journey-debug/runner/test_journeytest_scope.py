import unittest
from product_settings_smoke import verify_grpc_socket,verify_control_socket,apk_identity,PACKAGE,ACTIVITY,HostBoundaryHold
from product_capture_smoke import note_own_window,PERMISSION_DIALOGS,RECORD,NOTIFY

class JourneyScope(unittest.TestCase):
    def test_exact_package_label_fq_activity(self):
        good=f"package: name='{PACKAGE}' versionCode='3'\napplication-label:'MeetMeKit Synthetic Journey Test'\napplication: label='MeetMeKit Synthetic Journey Test' icon='res/drawable/meetmekit_launcher.xml'\nlaunchable-activity: name='{ACTIVITY}' label='' icon=''\n"
        apk_identity(good)
        for bad in (good.replace(PACKAGE,'com.inpersonmeetkit.app'),good.replace('MeetMeKit Synthetic Journey Test','MeetMeKit'),good.replace(ACTIVITY,PACKAGE+'.MainActivity')):
            with self.assertRaises(AssertionError):apk_identity(bad)
        self.assertEqual(PERMISSION_DIALOGS[RECORD][1],'Allow MeetMeKit Synthetic Journey Test to record audio?')
        self.assertEqual(PERMISSION_DIALOGS[NOTIFY][1],'Allow MeetMeKit Synthetic Journey Test to send you notifications?')
        def receipt(n):return f'mCurrentFocus=Window{{abc u0 {n}}}\nmFocusedApp=ActivityRecord{{def u0 {n} t1}}'
        self.assertTrue(note_own_window(receipt(PACKAGE+'/'+ACTIVITY)))
        self.assertFalse(note_own_window(receipt(PACKAGE+'/.MainActivity')))
    def test_exact_grpc_owner_listener(self):
        good='LISTEN 0 128 127.0.0.1:8554 0.0.0.0:* users:(("qemu-system",pid=73,fd=55))'
        v6=good.replace('127.0.0.1:8554','[::1]:8554')
        self.assertEqual(verify_grpc_socket(good,73),'127.0.0.1:8554');self.assertEqual(verify_grpc_socket(v6,73),'[::1]:8554')
        cases=[('', 'GRPC_LISTENER_ABSENT'),(good+'\n'+v6,'GRPC_LISTENER_DUPLICATE'),(good.replace('127.0.0.1','0.0.0.0'),'GRPC_LISTENER_LOOPBACK'),(v6.replace('[::1]','[::]'),'GRPC_LISTENER_LOOPBACK'),(good.replace('pid=73','pid=74'),'GRPC_LISTENER_OWNER'),(good+'\n'+good,'GRPC_LISTENER_DUPLICATE'),(good.replace('pid=73','pid=73,pid=74'),'GRPC_LISTENER_OWNER')]
        for bad,code in cases:
            with self.assertRaises(HostBoundaryHold) as caught:verify_grpc_socket(bad,73)
            self.assertEqual(caught.exception.code,code)
    def test_default_console_adb_strict(self):
        for port,prefix in ((5554,'CONSOLE'),(5555,'ADB')):
            good=f'LISTEN 0 128 127.0.0.1:{port} 0.0.0.0:* users:(("qemu",pid=73,fd=55))'
            self.assertEqual(verify_control_socket(good,73,port),f'127.0.0.1:{port}')
            v6=good.replace('127.0.0.1:', '[::1]:').replace('0.0.0.0:*','[::]:*').replace('fd=55','fd=56')
            if port==5554:
                self.assertEqual(verify_control_socket(good+'\n'+v6,73,port),'127.0.0.1:5554,[::1]:5554')
                with self.assertRaises(HostBoundaryHold) as caught:verify_control_socket(good+'\n'+v6.replace('pid=73','pid=74'),73,port)
                self.assertEqual(caught.exception.code,'CONSOLE_LISTENER_OWNER')
            else:
                with self.assertRaises(HostBoundaryHold) as caught:verify_control_socket(good+'\n'+v6,73,port)
                self.assertEqual(caught.exception.code,'ADB_LISTENER_DUPLICATE')
            for bad,suffix in (('', 'ABSENT'),(good+'\n'+good,'DUPLICATE'),(good.replace('127.0.0.1','0.0.0.0'),'LOOPBACK'),(good.replace('pid=73','pid=74'),'OWNER')):
                with self.assertRaises(HostBoundaryHold) as caught:verify_control_socket(bad,73,port)
                self.assertEqual(caught.exception.code,prefix+'_LISTENER_'+suffix)
if __name__=='__main__':unittest.main()
