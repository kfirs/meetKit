"""Static integration guard for actual V3 product media entry points; no Android runtime."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
MAIN=(ROOT/'app/src/main/java/com/inpersonmeetkit/app/MainActivity.java').read_text()

class MediaIntegration(unittest.TestCase):
    def test_selected_fence_and_partial_label(self):
        self.assertIn('row.sameMedia(r)',MAIN)
        self.assertIn('play(found[0],mid,generation,row.saved)',MAIN)
        self.assertIn('viewPhoto(found[0],row.label,mid,generation,row.saved)',MAIN)
        self.assertIn('savedMedia.add(known.contains(f.getName()))',MAIN)
        self.assertIn('selected[0]=LocalMediaViewer.decodePhoto(file)',MAIN)
        self.assertIn('saved?"Saved local photo":"Unverified partial photo. Original retained."',MAIN)
    def test_no_autoplay_and_scoped_controls(self):
        prepare=MAIN.split('        void prepare(){',1)[1].split('        void command(',1)[0]
        self.assertNotIn('.start()',prepare)
        self.assertIn('p.prepare()',prepare)
        command=MAIN.split('        void command(String action,int position){',1)[1].split('        void pollPlayer()',1)[0]
        self.assertIn('if(!uiOwner())return;',command)
        self.assertIn('if(!owner()||!ready||player==null)return;',command)
        self.assertIn('selectedMediaFence.startIfCurrent(mid,selection',command)
        self.assertIn('if(duration<=0||position<0||position>duration)return;',command)
    def test_cleanup_and_actual_duration(self):
        self.assertIn('handler.postDelayed(poll,500)',MAIN)
        self.assertIn('duration=player.getDuration()',MAIN)
        self.assertIn('position=player.getCurrentPosition()',MAIN)
        self.assertIn('handler.removeCallbacks(poll);if(panel!=null)panel.close()',MAIN)
        self.assertIn('if(playbackGeneration.compareAndSet(generation,generation+1))',MAIN)
        self.assertIn('if(player!=null)player.release();player=null;playbackActive.set(false);',MAIN)
        self.assertIn('Playback release unconfirmed. Restart the app before recording.',MAIN)
        self.assertIn('if(playbackActive.get())',MAIN)
        self.assertIn('onDestroy(){detailBack.clear();dismissPreferenceChoice();stopSelectedMedia();retireProductHebrewDetail();if(hebrewSetupPanel!=null)hebrewSetupPanel.detach();if(connectionPanel!=null)connectionPanel.detach();retireSelectedAgent();super.onDestroy();}',MAIN)
        self.assertIn('if(!selectedMeeting.isEmpty())closeSelectedMeeting();else stopSelectedMedia();',MAIN)

if __name__=='__main__':unittest.main()
