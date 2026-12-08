# PDFs

Use this when your site has a PDF, or a folder of them, and you want to know whether a
[screen reader](../glossary.md) can read it and what to do if not. Claude starts with a
question that often makes the repair unnecessary: does this need to be a PDF at all?

## What to say

- `Can a screen reader read this PDF? https://www.example.edu/department/files/handbook.pdf`
- `Which of the PDFs on https://www.example.edu/department/forms/ are worst?`
- `Turn this PDF into a web page` (then give the file or its address)

## What happens

1. Claude asks whether the document needs to be a PDF. Keep it as a PDF when it has to be
   printed or signed exactly as laid out, when it is a legal or archival record that must
   stay as issued, or when it is someone else's document that your site only links to.
2. Otherwise the content belongs on a web page. Claude offers to convert it: it reads the
   document and hands back page content you can paste into WordPress, with a list of what
   you need to confirm. If people still want something to print, the PDF stays beside the
   page as the print copy.
3. If the PDF has to stay, or you want it checked first, Claude runs the check. You can give
   one file, one web address, a folder, a list, or a web page whose linked PDFs should all be
   checked. Several PDFs are ranked worst first.
4. Claude leads with the verdict and the reason, then goes through the findings in order of
   harm. For each one it says who it affects and what fixes it.

There are four verdicts that name a route:

| Verdict | What it means |
|---|---|
| better as a web page | Short, no form, no usable [tags](../glossary.md). A page is less work than a repair. |
| fixable from the source document | Fix it in Word, Google Docs, LibreOffice, PowerPoint or InDesign and export again. |
| needs a PDF editor | Something can only be changed inside the PDF, such as form fields or scanned pages. |
| start again from the source | The pages are pictures of text. There is nothing in the file to repair. |

This check needs Python only. When it fetches a PDF from the web it obeys the site's
[robots.txt](../glossary.md), waits a second between downloads from one site, and skips
files over 40 MB.

## What you get

For one PDF, the result is shown in the conversation and no file is written unless you ask
for one. For several PDFs, three files go in `site-optimization/pdfs` in your Documents folder: a
report to open in your browser, a workbook to work through, and a data file Claude reads. A second
check on the same day gets its own files, ending in `-2`, so the first report is kept.

The start of the result for a three-page test PDF with no tags. The lines were wrapped and
the rest of the result was left out. Nothing else was changed.

```
PDF check: visitor-handbook.pdf
Verdict: better as a web page
Why: 3 pages with no form to fill in and no usable tags. Publishing the content as a web
     page is usually less work than repairing the PDF, and it works on a phone. If it has
     to stay a PDF, export it again from the source document with tags.

What was found, most serious first:
  1. The PDF is not tagged, so it has no headings, lists, tables or reading order a program
     can use.
     Who it affects: A screen reader has to guess the order of the text, and reads columns,
     sidebars and tables as one run of words.
```

Every result ends with what the check cannot see and what a person still has to check. The
check reads the file's structure. It does not read the pages, so it cannot tell whether the
[reading order](../glossary.md) makes sense or whether a picture's alternative text is right.

## What to do next

Claude asks what program the document was written in and whether you still have that file.
The fix is nearly always made there, and the PDF exported again. Use **Save As** or
**Export** and never **Print**, because printing to PDF leaves the tags out. Claude gives you
the steps for the program you have.

Ask Claude to check the new file. When the check finds nothing, do the checks only a person
can do. Listen to a few pages with a screen reader (NVDA on Windows and VoiceOver on a Mac
are free), and read each picture's alternative text.

If you publish the content as a page, check that page with
[Checking one page or a draft](page-check.md). This check reads PDFs only. For a Word file
that has to stay a download, use Word's own check: **Review**, then **Check Accessibility**.

## Common questions

### It says "It is not a PDF", or that the file's structure could not be read

"Not a PDF" means the address returned a web page, often a sign-in or error page. Download
the file and ask Claude to check the saved copy. A structure that could not be read means the
file is damaged or fully encrypted. Open it in a PDF reader. If it asks for a password, you
need a copy exported without one.

### The check found nothing. Can I call the PDF finished?

"Nothing found by this check" means the structure looks sound. The manual checks above are
what is left, and [what the checks cannot tell you](../what-the-checks-cannot-tell.md) says
why.

### I do not have Acrobat Pro, or I no longer have the original document

Most fixes do not need Acrobat Pro. They are made in the source document. A paid PDF editor
is needed for fillable form fields, for security settings that block assistive technology,
and for scanned pages that must stay as they are. Without the original there is no free and
easy repair, and the least work is to publish the content as a web page.

### Our page says an accessible version is "available on request"

Claude reports that as a problem. A reader who needs that version has to ask and wait for
something everyone else gets at once. Publish the accessible version itself.

[Back to the overview](../../README.md)
