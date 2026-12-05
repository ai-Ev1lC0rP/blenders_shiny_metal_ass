# Prompt 4: the blind judge (step 4)

Make the sheet first: `python tools/blind_sheet.py renders/views/q_front.png reference.jpg --out judge/round1`.
Give the judge only `judge/round1/sheet.png`, in a fresh agent with no history.

> Here are two images, A and B. One was made by a professional 3D artist.
> Which one? How sure are you, from 1 to 10? Name the three things that gave it away.

Write the pass rule down before round one, for example: "pass when two fresh judges in a row
pick ours or say they cannot tell". The judge's three giveaways go back to the builders as the
next round of fixes. A blind pass means "ready to show the person", not "approved".
The judge sees stills only: motion and sound are yours to judge.
