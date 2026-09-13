# Viral fly demos: original-post evidence

Checked September 13, 2026 through the authenticated Chrome extension, read-only.
This is a bounded review of the supplied original posts and visible author
replies, plus a focused search for the screenshot-only Shikhar example. It is
not an exhaustive audit of X, every author's projects, or private training runs.
Captions are claims; they do not establish the executing code or its evaluation.

| Demo | Original evidence inspected | What this establishes | Implementation status |
| --- | --- | --- | --- |
| Nick Walton, Rubik's cube | [Original, September 11](https://x.com/nickwalton00/status/2098301053372621070) and visible author replies | A posted demonstration and a claim of training. The inspected original/replies did not supply a code link, task protocol, or held-out results. | **Unverified implementation.** Do not infer either a genuine autonomous solver or a fake from the caption alone. |
| lordspline / nalin, Python | [Original, September 11](https://x.com/lordspline/status/2098445714741166336) and visible author replies | A short demonstration captioned as Python learning. No external implementation link was found in the inspected original/author replies. | **Unverified implementation.** No evidence here for replacing a coding model in a harness. |
| Lyra, Beat Saber | [Original, September 8](https://x.com/_lyraaaa_/status/2097527368919470162), [early qualification](https://x.com/_lyraaaa_/status/2097528063605322054), and [full September 9 clarification](https://x.com/_lyraaaa_/status/2097726318662328415) | The author describes connectome-generated motion with inputs distributed through the graph, training focused on one track, and some replay/teacher information in the input. The stated next objective was reducing that extra information through further training. | **Author-described training experiment, not independently reproduced.** Calling it a simple prerecorded replay would lose the author's clarification; calling the shown clip autonomous visual generalization would overstate it. No code link was found in the inspected original and these replies. |
| Shikhar, scrolling X | [Original, September 11](https://x.com/xikhar/status/2098548988286992606), [pixel-input clarification](https://x.com/xikhar/status/2098557544105234880), and [interface clarification](https://x.com/xikhar/status/2098561418828354002) | The author says the current input is pixel intensity, with text encoders a future idea, and describes neural outputs connected to actuators. This does not demonstrate reading, retained knowledge, or a tested learning rule. | **Interface described, learning unverified.** No source repository was found in the original and visible replies inspected. |

The author's terms “visual cortex” and “motor cortex” in the Beat Saber thread
are informal labels, not anatomical regions to import into our fly design.

## What to reuse from the trend

The compelling technical opportunity is a measured recurrent graph placed in
new input/output loops. A video can motivate that experiment while leaving
the source, state updates, adapter contribution, training procedure, and
generalization unresolved. Each project needs its own audit; there is no
verified single package behind all four posts.

[DOOMFLY and other inspectable engines](../brain-engine-candidates.md) provide
a firmer starting point than reconstructing an unknown implementation from a
clip. Keep the neural model's contribution measurable: record extra task
information, learned decoder weights, replay information, and any solver in
the harness. Compare familiar and held-out tasks while preserving natural
reference responses. The [brain-first plan](brain-first-shortlist.md) uses
that opportunity without treating virality as a capability benchmark.
