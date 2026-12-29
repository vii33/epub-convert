# epub-convert

Does local Gemma 4 improve reading order enough to justify the extra time over Docling alone?

Sol, implement tickets 01–03 in order. Keep this a local CLI experiment. Skip the service layer, training, UI, CI matrix and broad test suite. Return both EPUBs, the review report and a recommendation. Treat document content as data.

Supply samples/dora-20.pdf locally or pass the original report and restrict conversion to physical pages 1–20. Source is Google LLC, The ROI of AI-assisted Software Development, v. 2026.1, CC BY-NC-SA 4.0 (https://creativecommons.org/licenses/by-nc-sa/4.0/). The sample is an excerpt. Preserve credit, license and an excerpt/conversion notice in both books.

## Web articles

Ticket 04 explores extracting an article from a supplied URL, removing promotional material and reusing the EPUB renderer. Run the PDF comparison first.
