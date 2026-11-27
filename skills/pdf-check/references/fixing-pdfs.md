# Fixing a PDF without Acrobat Pro

Read this before telling anyone how to fix a problem the check found.

Nearly every fix is made in the document the PDF came from and exported again. The PDF is the
output, and repairing the output by hand is slow, needs a paid editor, and is lost the next
time someone exports the document. So the first two questions are always: what program was it
written in, and do you still have that file?

Each step below says where it comes from. "Confirmed" means the vendor's own page was read on
2026-11-27 and says this. "Unverified" means it is written from general knowledge and was not
confirmed against the vendor's page, so check the menu on the person's screen before relying on
it, and say so if it does not match. Menus move between versions. When a step does not match
what the person sees, ask them what they do see.

## Contents

- [Which route for which problem](#which-route-for-which-problem)
- [Export a tagged PDF](#export-a-tagged-pdf)
- [Fix each problem in the source document](#fix-each-problem-in-the-source-document)
- [When the source document is gone](#when-the-source-document-is-gone)
- [When a paid PDF editor cannot be avoided](#when-a-paid-pdf-editor-cannot-be-avoided)
- [Checking the result](#checking-the-result)
- [Sources](#sources)

## Which route for which problem

| What the check found | Fixed where | Paid PDF editor needed? |
|---|---|---|
| Pages are pictures with no real text | The original document, exported again. With no original: recognize the text and rebuild, or retype as a web page. | Only if it must stay a PDF and there is no original |
| Not tagged | The source document, exported with tags on | No, if the source exists |
| Tagged, but tags are sparse or marked suspect | The source document, exported again | No, if the source exists |
| Table with no header cells | The source document: mark the header row | No, if the source exists |
| No headings, or levels out of order | The source document: use real heading styles | No, if the source exists |
| Figures without alternative text | The source document: add alternative text or mark as decorative | No, if the source exists |
| No title, or a file name as the title | The source document's properties | No. Free PDF tools that edit properties exist, but none was confirmed here. |
| No document language | The source document's language setting | No, if the source exists |
| Links not in the tag tree | The source document: make them real hyperlinks | No, if the source exists |
| No bookmarks in a long document | The export options | No, if the source exists |
| Form fields without descriptions, or not tagged | Inside the PDF. Word does not export fillable fields. | Yes, or replace it with a web form |
| Security settings block assistive technology | Export again without security, or change the setting with the password | Yes, unless it can be exported again |
| XFA form | Rebuild it | Yes, or replace it with a web form |

## Export a tagged PDF

Never make the PDF with Print, in any program. WebAIM puts it this way: "Never create a PDF
with the 'Print' option in Office, or in any other program", because "heading structure,
alternative text, and any other tag structure is lost" (confirmed, source 8).

### Word, PowerPoint and Excel on Windows

Confirmed, source 1. Microsoft gives one set of steps for Office on Windows:

1. Run the Accessibility Checker first: Review > Check Accessibility (source 3).
2. File > Save As, or File > Save a Copy.
3. Choose PDF (*.pdf) as the file type, then More options, or Browse to pick a folder.
4. In the Save As box, select Options.
5. Make sure "Document structure tags for accessibility" is checked, then OK.

In Word the same Options box has "Create bookmarks using", with the choice "Headings", and
"Document properties" (confirmed for Word, source 2). Check both: the first gives a long
document its bookmarks, the second carries the title into the PDF.

### Word and PowerPoint on a Mac

Confirmed, source 1:

1. File > Save As (Command + Shift + S).
2. Under File Format, choose PDF.
3. Select "Best for electronic distribution and accessibility (uses Microsoft online
   service)". Microsoft says of this option: "This ensures the PDF is tagged."
4. Export.

The other choice in that box, "Best for printing", is the one to avoid (unverified that it
leaves tags out; Microsoft's page only says which option tags the file).

The sources disagree about PowerPoint on a Mac. WebAIM's page, last updated May 31, 2023, says
"PowerPoint cannot export a tagged PDF in any version of Office for Mac" (source 8).
Microsoft's page gives the Mac steps above without limiting them to Word. Which is true for
the person's version was not tested here, so after exporting from PowerPoint on a Mac, run the
check on the new PDF and look at the "Tagged" line.

### Word for the web

Confirmed, source 1: File > Save As > Download as PDF. Whether the downloaded file carries
every tag the desktop export does is unverified. Check the result.

### LibreOffice

Confirmed, sources 5 and 6:

1. Tools > Check Accessibility, and fix what it lists.
2. File > Export As > Export as PDF, General tab.
3. Check "Universal Accessibility (PDF/UA)". This turns on "Tagged PDF (add document
   structure)", which cannot then be turned off. If you prefer not to use the PDF/UA option,
   check "Tagged PDF (add document structure)" by itself.
4. Check "Export outlines" to turn the headings into bookmarks.

LibreOffice's page lists what the document has to meet for the PDF/UA export, among them:
"The document title is set", "The document language is set, or all styles in use have the
language property set", "All images, graphics, OLE objects have an alternate (alt) text or a
title", "Tables do not contain split or merged cells", and headings that "increase
sequentially with no skips" (confirmed, source 6). Tools > Check Accessibility reports on
these before exporting.

A PDF made this way claims to follow PDF/UA. That is the program's claim about its own output.
It is still a file a person has to check.

### Google Docs

File > Download > PDF Document (the menu path is unverified).

Confirmed, source 7: Google announced on December 6, 2024 that PDFs exported from Docs carry
"improved tagging for paragraphs, headings, hyperlinks, image alt text, and lists", with the
rollout expected to finish by mid January 2025, and on March 14, 2025 that it was adding
"support for tables, equations, and checkboxes". What a PDF downloaded
before those dates carried is not stated, so the fix for an old one may be nothing more than
downloading it again and checking the new file.

Unverified: whether the export sets the document title and language, and whether a table's
first row is tagged as header cells. Run the check on the downloaded PDF and read the
"Document title", "Document language" and "Tables" lines.

### InDesign

Adobe's help pages refused automated reading, so these steps were confirmed only against the
excerpts a web search showed from them (sources 9 to 11). Treat the labels as unverified:

1. Give every paragraph style an export tag: Paragraph Style Options > Export Tagging, and
   choose the PDF tag (H1, H2, P).
2. Put the content in reading order in the Articles panel, and turn on "Use for Tagging Order
   in Tagged PDF" in the panel's menu (older versions call it "Use for Reading Order in Tagged
   PDF").
3. Add alternative text: Object > Object Export Options > Alt Text. Decorative items are
   marked as Artifact on the Tagged PDF tab of the same box.
4. File > Export > Adobe PDF (Print), with "Create Tagged PDF" checked.

A common InDesign result is a PDF that is tagged and has no headings at all, because step 1
was skipped and every style was exported as a plain paragraph. The check shows this as
"Tagged: yes" with "Headings: none".

## Fix each problem in the source document

### Headings

Use the program's real heading styles (Heading 1, Heading 2) instead of large bold text. Start
at Heading 1 and do not skip a level. Microsoft: "Use the built-in Title and Subtitle styles
specifically for the title and subtitle of the document", and the built-in heading styles for
headings (confirmed, source 3). Google Docs and LibreOffice have the same styles in their
paragraph style menu (unverified menu names).

### Tables

Mark the header row. In Word for Windows: "On the Design tab, choose the Table Styles Options
group, and then choose Header row" (confirmed, source 3). Microsoft's page gives no steps for
this on a Mac. Keep tables simple: one header row, no merged or split cells, no table used
only to line things up. Word treats a table with no borders and no shading as a layout table
when it writes the PDF (confirmed, source 4), which is the right outcome for a layout table
and the wrong one for real data set without borders.

Word's "Repeat Header Rows" setting is often recommended for this. Microsoft's accessibility
page does not mention it, so whether it changes the tags is unverified.

### Alternative text

In Word, PowerPoint and Excel: right-click the picture and choose "View Alt Text". The pane
has a "Mark as decorative" checkbox for pictures that carry no information. Office 2019 to 2024
label these "Edit Alt Text" and "Decorative" (confirmed, source 12). In Google Docs and
LibreOffice the alternative text is in the image's options or properties (unverified menu
names).

Write what the picture is there to tell the reader. A chart needs its message and the numbers
that matter. A photo of a building beside the building's address may need nothing but being
marked decorative.

### Title

In Word, PowerPoint and Excel on the desktop: File > Info, then point at the Title property
and type (confirmed, source 13). Whether Word for the web can set it is unverified. Keep
"Document properties" checked when exporting from Word on Windows (source 2). Word for Windows from version 2408
and Word for Mac from 16.89 carry the title and language into the PDF (confirmed, source 4).

In LibreOffice: File > Properties > Description > Title (unverified). In Google Docs the
file's name is the nearest thing to a title (unverified whether it becomes the PDF's title).

### Language

Set the language of the text in the program it was written in. In Word this is under Review >
Language (unverified path). In LibreOffice it is under Tools > Language (unverified path).

### Links

Make each link a real hyperlink with text that says where it goes, instead of a pasted
address. All four programs do this with Insert > Link (unverified menu names).

### Bookmarks

In Word on Windows, in the PDF Options box: "Create bookmarks using", then "Headings"
(confirmed, source 2).
In LibreOffice: "Export outlines", described as "Select to export all headings in Writer
documents as PDF bookmarks" (confirmed, source 5). Both depend on the document having real
headings.

### Reading order

In a document written top to bottom in one column, the order of the text in the source is the
reading order of the PDF. Trouble comes from text boxes, columns made with tabs or tables, and
floating pictures. In PowerPoint the order of objects on each slide is set in the Selection
Pane or the Reading Order pane (unverified names). The check cannot see reading order at all.
Listening to the PDF is the test.

## When the source document is gone

Say this plainly: without the original, there is no free and easy repair. The choices, from
least work to most:

1. Publish the content as a web page (`web-page-instead.md`). For a short document this is
   usually an hour's work and the result is better than the PDF was.
2. Rebuild a source document. Word can open a PDF and convert it to an editable document, and
   Google Drive can open a PDF or a scan with Google Docs, recognizing the text (both
   unverified here; both produce a rough copy). Proofread it against the original line by
   line, above all numbers and names, fix the headings, tables and alternative text, and
   export a tagged PDF.
3. Have the PDF tagged by someone with a PDF editor: a colleague with Acrobat Pro, the
   organization's accessibility or web team, or a paid remediation service.
4. If someone on the team is comfortable installing Python packages, the advanced tools in
   this skill can repair tags inside the PDF (`advanced-audit.md`).

For a scan, text recognition (OCR) comes first in every route but the first, and recognized
text always needs proofreading.

## When a paid PDF editor cannot be avoided

- Fillable form fields. Their descriptions, tab order and tags are set inside the PDF.
- Security settings that block copying for assistive technology, when the file cannot be
  exported again. Changing them needs the password that set them.
- Scanned pages that must stay in the PDF as they are (a signed record): text recognition and
  tagging are done in the editor.
- Any tagging repair when the source is gone and the content cannot move to a web page.

Acrobat's accessibility checker and its Reading Order tool are Acrobat Pro features. Adobe's
pages say Acrobat Standard has some of the functionality and the free Reader has none
(sources 14 and 15, read as search excerpts only). Other PDF editors exist. None was tested
for this skill, so do not recommend one by name as known to work.

## Checking the result

1. Run `pdf_triage.py` on the new PDF.
2. Listen to a few pages with a screen reader. NVDA on Windows and VoiceOver on a Mac are free.
3. On Windows, the free PAC checker tests a PDF against PDF/UA and shows what a screen reader
   would get (source 16). It is a Windows program only.

None of these lets anyone say the PDF "is accessible". Together they say what was checked.

## Sources

Read on 2026-11-27 unless noted.

1. Microsoft, "Create accessible PDFs":
   https://support.microsoft.com/en-us/office/create-accessible-pdfs-064625e0-56ea-4e16-ad71-3aa33bb4b7ed
2. Microsoft, "Save or convert to PDF or XPS in Office Desktop apps":
   https://support.microsoft.com/en-us/office/save-or-convert-to-pdf-or-xps-in-office-desktop-apps-d85416c5-7d77-4fd6-a216-6f4bf7c7c110
3. Microsoft, "Make your Word documents accessible to people with disabilities":
   https://support.microsoft.com/en-us/office/make-your-word-documents-accessible-to-people-with-disabilities-d9bf3683-87ac-47ea-b91a-78dcacb3c66d
4. Microsoft Learn, PDF accessibility in Word and in Office 2024:
   https://learn.microsoft.com/office/pdf/word/wordpdfaccessibility and
   https://learn.microsoft.com/office/pdf/office2024pdfaccessibility
5. LibreOffice Help, "PDF Export General":
   https://help.libreoffice.org/latest/en-US/text/shared/01/ref_pdf_export_general.html
6. LibreOffice Help, "Universal Accessibility (PDF Export)":
   https://help.libreoffice.org/latest/en-US/text/shared/01/ref_pdf_export_universal_accessibility.html
7. Google Workspace Updates, December 6, 2024 and March 14, 2025:
   https://workspaceupdates.googleblog.com/2024/12/release-notes-12-06-2024.html and
   https://workspaceupdates.googleblog.com/2025/03/release-notes-03-14-2025.html
8. WebAIM, "PDF Accessibility: Converting Documents to PDF", last updated May 31, 2023:
   https://webaim.org/techniques/acrobat/converting
9. Adobe, "Creating accessible PDFs" (InDesign), search excerpts only:
   https://helpx.adobe.com/indesign/using/creating-accessible-pdfs.html
10. Adobe, "Use tags for accessible PDFs" (InDesign), search excerpts only:
    https://helpx.adobe.com/indesign/desktop/interactive-elements-and-forms/forms-and-pdfs/use-tags-for-accessible-pdfs.html
11. Adobe, "Apply object export options" (InDesign), search excerpts only:
    https://helpx.adobe.com/indesign/desktop/add-graphics-and-media/manage-frames-and-objects/apply-object-export-options.html
12. Microsoft, "Add alternative text to a shape, picture, chart, SmartArt graphic, or other object":
    https://support.microsoft.com/en-us/office/add-alternative-text-to-a-shape-picture-chart-smartart-graphic-or-other-object-44989b2a-903c-4d9a-b742-6a75b451c669
13. Microsoft, "View or change the properties for an Office file":
    https://support.microsoft.com/en-us/office/view-or-change-the-properties-for-an-office-file-21d604c2-481e-4379-8e54-1dd4622c6b75
14. Adobe, "Create and verify PDF accessibility (Acrobat Pro)", search excerpts only:
    https://helpx.adobe.com/acrobat/using/create-verify-pdf-accessibility.html
15. Adobe, "Reading Order tool for PDFs (Acrobat Pro)", search excerpts only:
    https://helpx.adobe.com/acrobat/using/touch-reading-order-tool-pdfs.html
16. PDF Association, "PAC" product page: https://pdfa.org/product/pac/
