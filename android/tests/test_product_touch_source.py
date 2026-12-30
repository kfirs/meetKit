"""Source-only checks for optional UX post-qualification candidate."""
import pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]/"app/src/main/java/com/inpersonmeetkit/app"
class ProductTouchSourceTest(unittest.TestCase):
    def test_fields_and_choice_rows_have_minimum_touch_height(self):
        s=(ROOT/"MainActivity.java").read_text()
        field=s.split("private EditText field(",1)[1].split("private Button button(",1)[0]
        self.assertIn("v.setMinimumHeight(dp(48))",field)
        self.assertIn("choice.setMinHeight(dp(48));choice.setMinimumHeight(dp(48))",s)
        chooser=s.split("private void openPreferenceChoice(",1)[1].split("private void bindProductPreferences(",1)[0]
        self.assertIn("Button row=new Button(context)",chooser)
        self.assertIn("row.setMinimumHeight(dp(48));row.setMinHeight(dp(48))",chooser)
        self.assertIn("row.setOnClickListener",chooser)
        self.assertIn("row.setContentDescription(option.description())",chooser)
        self.assertIn("settings_agent_option",chooser)
        self.assertIn("settings_language_option",chooser)
        self.assertIn("settings_choice_cancel",chooser)
        self.assertIn("settings_choice_list",chooser)
        self.assertIn("cancel.setMinHeight(dp(48));cancel.setMinimumHeight(dp(48))",chooser)
        self.assertNotIn("new Spinner(",s)
        self.assertNotIn("getSelectedItemPosition()",s)
    def test_preference_choice_stays_draft_only_and_fenced(self):
        s=(ROOT/"MainActivity.java").read_text()
        chooser=s.split("private void openPreferenceChoice(",1)[1].split("private void bindProductPreferences(",1)[0]
        self.assertIn("preferenceChoiceDialog!=dialog||!canChoosePreference()",chooser)
        self.assertIn("choices.choose(draftPreferences,option)",chooser)
        self.assertIn("if(chosen!=null){draftPreferences=chosen;bindProductPreferences();}",chooser)
        self.assertNotIn("getSharedPreferences",chooser)
        self.assertIn('setNegativeButton("Cancel",null)',chooser)
        self.assertIn("dialog.setOnDismissListener",chooser)
        self.assertIn("dismissPreferenceChoice();historyFocus.advance();if(tab!=requested)cameraForegroundEpoch++;tab=requested",s)
        self.assertIn("if(!editable)dismissPreferenceChoice()",s)
        self.assertIn("visible=false;dismissPreferenceChoice()",s)
        self.assertIn("captureForeground&&!isDestroyed()&&tab==2",s)
        self.assertIn("!CaptureService.running&&!CaptureService.launchPending&&!operation.get()",s.split("private boolean canChoosePreference()",1)[1].split("private void dismissPreferenceChoice()",1)[0])
        save=s.split("private void saveProductPreferences()",1)[1].split("private void requestHistory()",1)[0]
        self.assertIn("Save local preferences?",save)
        self.assertIn("proposed=currentPreferenceDraft()",save)
        self.assertIn('prefs.edit().putString("v1",proposed.encode()).commit()',save)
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
        for method,next_method in (("private void showTab(","private Button preferenceChoiceButton("),("private void requestHistory(","private void renderHistory("),("private void closeSelectedMeeting(","@Override public void onBackPressed"),("private void loadSelectedMeeting(","private boolean currentSelection("),("private void changeEvidencePage(","private void renderSelectedMeeting("),("protected void onStop(","protected void onSaveInstanceState(")):
            self.assertIn("historyFocus.advance()",s.split(method,1)[1].split(next_method,1)[0])
        self.assertIn("historyFocus.current(focusEpoch))scroll.scrollTo(0,0)",s)
if __name__=='__main__':unittest.main()
