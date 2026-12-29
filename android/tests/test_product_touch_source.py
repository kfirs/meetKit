"""Source-only checks for optional UX post-qualification candidate."""
import pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
class ProductTouchSourceTest(unittest.TestCase):
    def test_fields_and_spinner_rows_have_minimum_touch_height(self):
        s=(ROOT/"MainActivity.java").read_text()
        field=s.split("private EditText field(",1)[1].split("private Button button(",1)[0]
        self.assertIn("v.setMinimumHeight(dp(48))",field)
        adapter=s.split("private TextView stylePreferenceRow(",1)[1].split("private void bindProductPreferences(",1)[0]
        self.assertIn("row.setMinHeight(dp(48))",adapter)
        self.assertIn("if(!dropdown)row.setTextColor(INK)",adapter)
        self.assertIn("stylePreferenceRow((TextView)super.getView",adapter)
        self.assertIn("stylePreferenceRow((TextView)super.getDropDownView",adapter)
    def test_nested_scroll_fences(self):
        s=(ROOT/"MainActivity.java").read_text()
        helper=s.split("private void revealHistoryTarget(",1)[1].split("private void changeEvidencePage(",1)[0]
        self.assertLess(helper.index("historyFocus.current(focusEpoch)"),helper.index("target.requestFocus()"))
        self.assertLess(helper.index("stillCurrent.getAsBoolean()"),helper.index("target.requestFocus()"))
        self.assertIn("target.requestRectangleOnScreen(new Rect",helper)
        self.assertNotIn("scroll.scrollTo(0,selectedPanel.getTop())",s)
        self.assertNotIn("scroll.scrollTo(0,meetingList.getTop())",s)
        page=s.split("private void changeEvidencePage(",1)[1].split("private void renderSelectedMeeting(",1)[0]
        self.assertIn("currentSelection(mid,generation)&&selectedDetail!=null&&selectedPage==page",page)
        self.assertIn("selectedRange.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE)",s)
        self.assertIn("visible&&!isDestroyed()&&tab==1&&selectedMeeting.isEmpty()",s)
        for method,next_method in (("private void showTab(","private static final String[] LANGUAGES"),("private void requestHistory(","private void renderHistory("),("private void closeSelectedMeeting(","@Override public void onBackPressed"),("private void loadSelectedMeeting(","private boolean currentSelection("),("private void changeEvidencePage(","private void renderSelectedMeeting("),("protected void onStop(","protected void onSaveInstanceState(")):
            self.assertIn("historyFocus.advance()",s.split(method,1)[1].split(next_method,1)[0])
        self.assertIn("historyFocus.current(focusEpoch))scroll.scrollTo(0,0)",s)
if __name__=='__main__':unittest.main()
