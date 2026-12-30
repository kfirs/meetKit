import unittest, struct, hashlib, json
from journeytest_after_capture import *
I='11111111-1111-4111-8111-111111111111'; M='22222222-2222-4222-8222-222222222222'; A='33333333-3333-4333-8333-333333333333'; B='44444444-4444-4444-8444-444444444444'; S='a'*64; K='b'*64

def raw_fixture():
    manifests={'meeting_id':M,'state':'finished','consent':True,'automatic_upload':False,'audio_completion_v1':{'installation_id':I,'meeting_id':M,'audio_seal_sha256':S,'ordered_audio':[{'id':r,'filename':r+'.m4a','decoded_frames':44100,'sample_rate':44100,'channels':1} for r in (A,B)]}}
    manifest=canonical(manifests);payload=struct.pack('>i',0x4d4b4c32)+b''.join(field(x) for x in (K,sha(manifest),I,M,S))+struct.pack('>i',2)
    for id,txt in [(A,'סינתטי בלבד'),(B,'עוד משפט')]:payload+=field(id)+struct.pack('>qiiq',44100,44100,1,16000)+field(txt)
    payload+=struct.pack('>q',32000);return payload+hashlib.sha256(payload).digest(),manifest
class Tests(unittest.TestCase):
    def test_valid_and_selected(self):
        r,m=raw_fixture();t=sidecar(r,m,M,I);self.assertEqual(t.frames,32000);self.assertEqual(len(t.segments),2)
        p=projection(t,(A,));self.assertEqual(p['selected_segment_ids'],[A]);self.assertEqual(p['synthetic_text_sha256'],sha('סינתטי בלבד'.encode()));self.assertNotEqual(p['transcript_version_digest'],projection(t,(A,B))['transcript_version_digest'])
    def test_bad_digest(self):
        r,m=raw_fixture();withbad=bytes([r[0]^1])+r[1:];self.assertRaises(Hold,sidecar,withbad,m,M,I)
    def test_wrong_meeting(self):
        r,m=raw_fixture();self.assertRaises(Hold,sidecar,r,m,A,I)
    def test_mutated_manifest(self):
        r,m=raw_fixture();self.assertRaises(Hold,sidecar,r,m+b' ',M,I)
    def test_duplicate_json(self):self.assertRaises(Hold,strict_json,b'{"a":1,"a":1}',100)
    def test_wrong_order_and_duplicate(self):
        r,m=raw_fixture();t=sidecar(r,m,M,I)
        self.assertRaises(Hold,projection,t,(B,A));self.assertRaises(Hold,projection,t,(A,A));self.assertRaises(Hold,projection,t,(M,))
    def test_malformed_speech(self):
        r,m=raw_fixture();t=sidecar(r,m,M,I);empty=Transcript(t.key,t.source,t.install,t.meeting,t.seal,(Segment(A,44100,44100,1,16000,'  '),),16000);self.assertRaises(Hold,projection,empty,(A,))
    def test_no_raw_content_in_selected_metadata(self):
        r,m=raw_fixture();p=projection(sidecar(r,m,M,I),(A,));self.assertNotIn('text',p);self.assertNotIn('audio',p);self.assertFalse('סינתטי'.encode() in canonical(p))
if __name__=='__main__':unittest.main()
