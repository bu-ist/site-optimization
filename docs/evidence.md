# The evidence behind site-optimization

site-optimization is a set of tools that help website editors find and fix accessibility problems, missing alt text, broken links, inaccessible PDFs and slow pages. Several of its design decisions rest on what disabled people and their organizations have said, and on published measurements. This page lists those decisions with the evidence for each, so that anyone deciding whether to trust the tools can check it.

## How the sources were read

The research was gathered in November 2026. Unless a passage says otherwise, each figure below was checked against the text of the page it links to. Where a source was read only as a machine-made summary, seen only as a search-result snippet, or known only through someone else's account of it, the passage says so. Forum threads were read in full. Their authors are private people and are not named here. Sources that could not be opened are listed in the last section.

Several surveys cited here come from WebAIM. WebAIM says of each that the sample was not controlled and may not represent the whole group.

## Findings are ranked by harm to visitors

A report lists first the problems that disabled visitors say stop them. The severity label a rule engine attaches to a rule does not set the order.

- The [WebAIM Screen Reader User Survey #10 (2024)](https://webaim.org/projects/screenreadersurvey10/), with 1,539 responses, asked people to pick their most problematic items from a list. In order, the top of the list is: CAPTCHA; interactive elements such as menus, tabs and dialogs that do not behave as expected; links or buttons that do not make sense; screens that change unexpectedly; lack of keyboard access; images with missing or improper alt text; complex or difficult forms; missing or improper headings. WebAIM says the order has been largely unchanged for 14 years.
- The [WebAIM Screen Reader User Survey #11 (2026)](https://webaim.org/projects/screenreadersurvey11/), with 1,780 responses, did not repeat that question. On headings it found that 67.8% of respondents would navigate by headings first when looking for information on a long page, and 88.3% find heading levels very or somewhat useful.
- How often a failure is detected is a different measure. The [WebAIM Million (2026)](https://webaim.org/projects/million/) found low-contrast text on 83.9% of one million home pages and missing image alt text on 53.1%. The Survey #10 list has no contrast item, so it cannot say where contrast belongs for readers with low vision. For them, the [WebAIM Survey of Users with Low Vision #2 (2018)](https://webaim.org/projects/lowvisionsurvey2/) is the closer source: 42.4% of its 248 respondents quit reading at least a few times a week because the text is too hard to read comfortably (14.8% every day, 27.6% a few times a week).
- First-person accounts name the same problems. Holly Tuke, a blind screen reader user writing for Scope in 2020, lists [five things she meets every day](https://business.scope.org.uk/5-most-annoying-website-features-i-face-as-a-blind-screen-reader-user-accessibility/): vague link and button text, images with no description, poor heading structure, forms with unlabeled fields or a CAPTCHA with no audio option, and audio or video that plays by itself. Anthony Lawlor, who has used a screen reader for almost thirty years, writes on [a vendor's blog (Allyant, 2024)](https://allyant.com/blog/common-yet-easily-fixable-accessibility-issues-i-encounter-on-most-websites-as-a-blind-user/) about unlabeled buttons, controls that answer only to a mouse, and leaving a page when his screen reader reports no headings.
- A [blog post by a blind member of AppleVis (2023)](https://www.applevis.com/comment/144830) says the well-known failures are daily events, and then lists problems that checkers do not name. Those appear under "Content checks beyond axe-core" below.
- For people with motor disabilities the only survey found is the [WebAIM Survey of Users with Motor Disabilities (2013)](https://webaim.org/projects/motordisabilitysurvey/). It had 46 responses and WebAIM asks readers not to generalize from it. In it, 60.9% said form labels make forms easier to use, 47.8% said headings benefit them and 43.5% said descriptive link text does.

## Every report says what automated checks cannot tell

Each report states what a machine checked and what still needs a person. No tool output uses "accessible" or "compliant" as a verdict.

- Deque, the company that maintains axe-core, reported in 2021 that automated tests found 57.38% of the issues in its audit data: more than 13,000 pages from over 2,000 audits. The figure counts issues by volume, not WCAG success criteria, and the data is the vendor's own, from its customers' first audits. Sources: [Deque's announcement](https://www.deque.com/blog/automated-testing-study-identifies-57-percent-of-digital-accessibility-issues/) and [its coverage report](https://www.deque.com/automated-accessibility-coverage-report/).
- The UK Government Digital Service [tested ten automated tools in 2017](https://accessibility.blog.gov.uk/2017/02/24/what-we-found-when-we-tested-tools-on-the-worlds-least-accessible-webpage/) on a page built with 143 known barriers. All ten together found 71% of them, and 42 barriers were missed by every tool. The best single tool found 41%, and that count includes its prompts to inspect something by hand. The test is old and the tools have changed since.
- The [WebAIM Million (2026)](https://webaim.org/projects/million/) says of its own automated results that finding no errors does not show a page is accessible or conformant.
- W3C's [Easy Checks](https://www.w3.org/WAI/test-evaluate/easy-checks/) carry the same warning: a page can seem to pass them and still have significant barriers.
- The National Federation of the Blind, in [Resolution 2021-04](https://nfb.org/resources/speeches-and-reports/resolutions/2021-resolutions), condemns vendors' claims that a product delivers compliance easily and protects against lawsuits. In the NFB's words, "complete and long-lasting accessibility requires more than a one-time installation of code".
- The American Council of the Blind, in [Resolution 2021-09](https://www.acb.org/2021-resolutions), says overlay products tell business owners, falsely, that their obligations are met and that nothing more needs doing.
- In April 2025 the US Federal Trade Commission [approved a final order](https://www.ftc.gov/news-events/news/press-releases/2025/04/ftc-approves-final-order-requiring-accessibe-pay-1-million) requiring accessiBe to pay $1 million and to stop claiming, without evidence, that its automated product makes a site WCAG-compliant.
- site-optimization drafts some fixes with AI, so it will be read against these positions. NFB [Resolution 2026-16](https://nfb.org/resources/speeches-and-reports/resolutions/2026-resolutions) asks that AI tools produce output conforming to WCAG 2.2 Level AA by default and that blind people take part in testing them.

## A guided manual pass is part of a page check

After the automated checks, a page check walks the editor through a short set of checks by hand: keyboard, zoom and reflow, headings, links, captions and forms.

- The figures in the previous section are the main reason. A large share of problems is not found by machine.
- W3C's [Easy Checks](https://www.w3.org/WAI/test-evaluate/easy-checks/) list 13 first checks that a non-specialist can do, among them headings, visible keyboard focus, zoom, captions, transcripts and form labels.
- Keyboard: lack of keyboard access is fifth in the [Survey #10](https://webaim.org/projects/screenreadersurvey10/) list. In the [motor disabilities survey (2013, 46 responses)](https://webaim.org/projects/motordisabilitysurvey/), 33.3% mainly use a keyboard or a device that acts like one, and 13.3% use speech recognition.
- Zoom and reflow: in the [low vision survey (2018, 248 responses)](https://webaim.org/projects/lowvisionsurvey2/), 29.7% most often magnify to between 200% and 400%, and 17.9% enlarge content to 400% or more. 48.4% use screen magnification software or settings and 44.0% use browser zoom. The W3C Low Vision Task Force's [user stories](https://www.w3.org/WAI/GL/low-vision-a11y-tf/wiki/User_stories_-_use_cases) (a 2016 working wiki, mostly written in the third person) describe a magnified page that has to be scrolled sideways to read each line.
- Color and glare: in the same survey 51.4% use some kind of high-contrast mode, and 71.2% of those who use one choose light text on a dark background. 61.3% report light or glare sensitivity. The [AppleVis blog post](https://www.applevis.com/comment/144830) adds that a page mixing light and dark sections cannot be fixed by inverting colors.
- Headings and links: see the heading figures from [Survey #11](https://webaim.org/projects/screenreadersurvey11/) above.
- Forms: complex or difficult forms are seventh in the Survey #10 list, and unlabeled fields are one of [Holly Tuke's five](https://business.scope.org.uk/5-most-annoying-website-features-i-face-as-a-blind-screen-reader-user-accessibility/).
- Captions are covered in their own section below.

## Alt text is drafted for a person to accept or correct

The alt-text tool proposes text, and a person who knows the image accepts or corrects it. A draft runs to about one sentence, says what is there without interpreting it, and does not infer who a person is. "Decorative" is not the default for a photograph. When an image is mostly text, the tool asks for the text to go in the page.

### Why a person decides

- Screen reader users can already get a machine description of an image. In [Survey #11 (2026)](https://webaim.org/projects/screenreadersurvey11/), 60.1% said they commonly use AI to generate image descriptions and 49.7% use it for in-depth description of complex images. What their own tools cannot supply is why the image is on the page.
- NFB [Resolution 2021-04](https://nfb.org/resources/speeches-and-reports/resolutions/2021-resolutions) makes the point about context: an automated tool sees two people in front of a building and cannot know that the description should give their names and the place.
- Léonie Watson, a blind screen reader user, [wrote in 2021](https://tink.uk/thoughts-on-screen-readers-and-image-recognition/) that image recognition beats having nothing, and that it is not better than a description from an author who knows what the image shows, why it is used and in what context.
- The American Foundation for the Blind [argued in 2025](https://afb.org/blog/entry/alt-text-age-ai) that AI tools should support the writing of alt text and that human-written alt text should come first.
- Veronica Lewis, who has low vision, [treats automatic alt text as a starting point](https://veroniiiica.com/how-to-write-alt-text-image-descriptions-visually-impaired) that needs editing, because it often misses the purpose of the image (post updated January 2026).
- Opinion among blind forum users is split. In an [AppleVis thread from June 2024](https://www.applevis.com/comment/171872) some posters prefer the rich descriptions they get by sending an image to an AI describer themselves, and others want a person to check anything important. In a [thread from May 2024](https://www.applevis.com/comment/168890) the opening post worries that widespread AI alt text will lead authors to stop writing their own.
- The organized blind position on AI description that readers run for themselves is favorable. NFB [Resolution 2024-08](https://nfb.org/resources/speeches-and-reports/resolutions/2024-resolutions) calls those tools very helpful and opposes rules that would stop them describing people.
- Trust in AI is low. In a [Fable survey of assistive technology users (2023)](https://makeitfable.com/article/insights-ai-and-accessibility/), 19% agreed that existing AI is trustworthy. Fable does not state the number of respondents, and the question was not about alt text.
- One study points the other way and also shows why review matters. [Raees and colleagues (2026)](https://arxiv.org/html/2602.08937v1) asked 12 university disability-services staff to write alt text for figures in research papers. Subject experts rated the AI-assisted text higher, but the writers said they lacked the expertise to check what the AI produced. It is a preprint with a small sample, and it is about scientific figures, not web photographs.

### About one sentence

- Adrian Roselli [tested a long alt text with screen readers](https://adrianroselli.com/2024/04/long-alt.html) in 2024. NVDA broke it into chunks and announced each as a separate graphic, and the example took about 1 minute 20 seconds to hear. He recommends no more than about a sentence. This is one practitioner's test, not a study of users.
- Veronica Lewis reports that [most guides recommend about 125 characters](https://veroniiiica.com/how-to-write-alt-text-image-descriptions-visually-impaired) for alt text on websites, with longer descriptions placed in visible text.
- Haben Girma, who is Deafblind, [asks for one to three sentences](https://habengirma.com/2016/10/12/producing-positive-disability-stories-a-brief-guide/) that carry the key visual information.
- [WebAIM's guidance on alt text](https://webaim.org/techniques/alttext/) says a few words are usually enough and a short sentence or two is sometimes right.
- For charts and other complex images, [W3C's tutorial](https://www.w3.org/WAI/tutorials/images/complex/) calls for a short description plus a long one elsewhere on the page.
- There is a dissenting view. Léonie Watson [argued in 2011](https://tink.uk/text-descriptions-and-emotion-rich-images/) that screen reader users skip what does not interest them, so a descriptive alt text on an atmospheric photo is not clutter.

### No interpretation

In the [June 2024 AppleVis thread](https://www.applevis.com/comment/171872), one poster prefers alt text written by a person because AI descriptions start to sound alike and tell her how to read the image. This rests on one thread.

### No inferred identity

[Bennett and colleagues (CHI 2021)](https://cmci.colorado.edu/idlab/assets/bibliography/pdf/Bennett-accessibility2021.pdf) interviewed 25 screen reader users. Participants wanted to be described in the words they use for themselves. When a describer cannot confirm who someone is, 24 of the 25 preferred concrete visual detail, such as hairstyle or clothing, over a label for race or gender. Practice does vary: Veronica Lewis [suggests giving race or ethnicity and gender](https://veroniiiica.com/how-to-write-alt-text-image-descriptions-visually-impaired) when a person's name is not available. The tool therefore uses a name when the page supplies one, describes only what is visible, and leaves anything else to the editor.

### "Decorative" is not the default for photographs

Léonie Watson's [2011 post](https://tink.uk/text-descriptions-and-emotion-rich-images/) argues that the decorative label is applied too widely. She accepts an empty alt attribute for things like horizontal rules and bullets, and not for photographs that give a page its feeling. This rests on one author.

### Images of text

W3C's [alt text decision tree](https://www.w3.org/WAI/tutorials/images/decision-tree/) says that when an image contains text that appears nowhere else, the alt text should include that text. W3C's draft [Accessibility Requirements for People with Low Vision (2016)](https://www.w3.org/TR/low-vision-needs/) notes that a reader's text-size settings do not enlarge text inside an image. Putting the text in the page serves both groups.

## PDFs: "should this be a web page?" comes first

A PDF check asks first whether the content should be a web page. Its report leads with reading order, tables and scanned pages. Suggested fixes do not assume the editor has Acrobat Pro. A page that offers an accessible version "on request" is flagged.

- In [Survey #11 (2026)](https://webaim.org/projects/screenreadersurvey11/), 85.6% of screen reader users said PDF documents are very or somewhat likely to pose accessibility issues, up from 75.1% in 2019.
- In an [AppleVis thread from October 2026](https://www.applevis.com/forum/macos-mac-apps/im-completely-blind-i-built-macos-pdf-reader-because-i-struggle-inaccessible), a blind software engineer describes building his own PDF reader after years of documents that were hard to navigate. He names broken reading order, badly structured tables, layouts and scanned pages. Those are the items the report leads with.
- In a [Fable survey on finance](https://makeitfable.com/insights/accessibility-in-finance/), assistive technology users were less satisfied with statements and documents than with any other financial tool, and 27% named more accessible statements as the single most useful change. Fable does not state the number of respondents, and the survey is about banks, not content sites.
- Several publishers advise HTML first. GOV.UK [explained in 2018](https://gds.blog.gov.uk/2018/07/16/why-gov-uk-content-should-be-published-in-html-and-not-pdf/) that PDFs do not change size to fit the browser. [Virginia Tech's guidance (2025)](https://bams.vt.edu/Articles/ada-title-ii-digital-accessibility) says to use PDFs only when necessary. [Dyslexia Scotland (2025)](https://dyslexiascotland.org.uk/dyslexia-friendly-typed-formats) says to avoid PDFs unless they are meant for print. The W3C Low Vision Task Force's [user stories](https://www.w3.org/WAI/GL/low-vision-a11y-tf/wiki/User_stories_-_use_cases) record the need for PDF text to reflow on mobile devices.
- On Acrobat Pro: NFB [Resolution 2025-16](https://nfb.org/resources/speeches-and-reports/resolutions/2025-resolutions) points out that Adobe's tools for checking and fixing PDF tags are in the paid product, which the resolution prices at a minimum of $19.99 a month, and not in the free Reader.
- On what a machine can check in a PDF: the [veraPDF documentation](https://docs.verapdf.org/validation/) says that for PDF/UA it runs only the checks a machine can verify. Reading order still needs a person.

The evidence on "available on request" is thin. No first-person account that addresses the phrase was found. What exists:

- ACB [Resolution 2021-09](https://www.acb.org/2021-resolutions), written about overlays, states a principle that applies here: ACB does not support a response to inaccessibility that gives assistive technology users a separate experience.
- A practitioner [writing on the WebAIM mailing list in 2019](https://webaim.org/discussion/mail_message?id=41241) argues for one accessible document and against keeping a second "accessible" copy. The post does not state whether its author has a disability.
- A [vendor's blog post (OpenText)](https://blogs.opentext.com/document-is-empty-how-inaccessible-online-documents-impact-screen-reader-users-in-their-own-words/) describes a video of screen reader users and says that without accessible documents people wait weeks for an alternate copy or ask a sighted person to read private papers to them. The video itself was not seen.
- The [HHS rule discussed below](https://www.federalregister.gov/documents/full_text/text/2026/05/11/2026-09266.txt) says in its preamble that a college receiving HHS funds is still expected to make course materials on its website accessible to an enrolled student who needs them. Providing a document on request is therefore still a legal route. That is a different thing from being what readers want.

## Automatic captions are a draft

A caption track made by speech recognition is treated as a draft that a person still has to edit. The check also asks for a transcript.

- W3C's [guidance on captions](https://www.w3.org/WAI/media/av/captions/) says automatically generated captions do not meet user needs or accessibility requirements unless they are confirmed to be fully accurate.
- The National Association of the Deaf, in a [letter to museums, libraries and galleries](https://www.nad.org/wp-content/uploads/2020/06/Museums-Libraries-Galleries.pdf), calls automatic captioning generally inaccurate and unreliable. It asks for captions that are accurate, identify speakers and include sound effects.
- Meryl Evans, who is deaf, [said in a 2020 interview](https://equalentry.com/qa-with-merylevans-digitalmarketingexpert/) that an advertised accuracy of 80 percent sounds high and is not. Her [captioning guide](https://meryl.net/captioned-videos-complete-guide/) asks for one or two lines of about 32 characters, and says a transcript is not a substitute for captions.
- An accuracy percentage is a poor pass mark. [Kafle and Huenerfauth (2017)](https://arxiv.org/abs/1712.02033), in a study with 30 deaf and hard-of-hearing participants, start from earlier findings that word error rate tracks human performance poorly. Only the abstract was read.
- Haben Girma [explains](https://habengirma.com/2024/05/16/add-descriptive-transcripts-to-make-your-videos-more-accessible/) that she can neither see nor hear video and reads transcripts in braille. She asks for transcripts that describe what is on screen as well as speech and key sounds.

Captions and transcripts serve different readers, and neither replaces the other.

## Content checks beyond axe-core

A page check adds checks on content that an editor controls. Reading-ease findings are presented as advice and never as WCAG failures.

No source cited here tested what axe-core covers. That its rules do not report these problems is the researchers' reading of the rule list and has not been verified.

- Fake headings and too many headings: the [AppleVis blog post](https://www.applevis.com/comment/144830) lists pages with no headings and pages with so many that heading navigation stops helping. In its comments, a blind accessibility auditor says text styled to look like a heading, and headings used only to make text bigger, are among the most common faults. Missing or improper headings are eighth in the [Survey #10](https://webaim.org/projects/screenreadersurvey10/) list.
- Link text: links or buttons that do not make sense are third in the Survey #10 list. W3C's [explanation of the link purpose criterion](https://www.w3.org/WAI/WCAG22/Understanding/link-purpose-in-context.html) notes that assistive technology can present a page's links as a list, where each link's text has to stand alone. The AppleVis post adds instructions that name a control or page without linking to it.
- Links that open a new tab: one of the W3C Low Vision Task Force's [user stories](https://www.w3.org/WAI/GL/low-vision-a11y-tf/wiki/User_stories_-_use_cases) describes a screen magnifier user who cannot see the browser's tabs and is disoriented when a link opens a new one without saying so. This rests on that one story.
- Layout tables: the AppleVis post describes a screen reader announcing a table and the reader going back to look for data that is not there. A commenter has turned table announcements off because of layout tables.
- Moving content: Holly Tuke writes that [audio or video that starts by itself](https://business.scope.org.uk/5-most-annoying-website-features-i-face-as-a-blind-screen-reader-user-accessibility/) drowns out her screen reader, and that she usually leaves when she cannot stop it. Facundo Corradini, writing about [a month of vertigo](https://alistapart.com/article/accessibility-for-vestibular/), names parallax scrolling, autoplaying carousels and background video. Eileen Webb, who has chronic migraines, [asks for a pause or stop control](https://source.opennews.org/articles/motion-sick/) on anything that moves. WCAG's Level A criterion on this, [Pause, Stop, Hide](https://www.w3.org/WAI/WCAG22/Understanding/pause-stop-hide.html), applies to movement that starts automatically and lasts more than five seconds. The criterion on [animation triggered by interaction](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html) is Level AAA.
- Clutter before the content: the AppleVis post's first complaint is the number of elements a screen reader user has to step through before reaching the content of a page. This rests on that post and its comments.
- Reading ease: W3C's [Making Content Usable for People with Cognitive and Learning Disabilities (2021)](https://www.w3.org/TR/coga-usable/) says its guidance goes beyond WCAG and is not required for conformance. WCAG's [Reading Level](https://www.w3.org/WAI/WCAG22/Understanding/reading-level.html) criterion is Level AAA. That is why these findings are advice. [Dyslexia Scotland (2025)](https://dyslexiascotland.org.uk/dyslexia-friendly-typed-formats) recommends sentences of up to 25 words, paragraphs of at most 5 lines, left-aligned text and the most important information first. A dyslexic reader [quoted by Scope (2023)](https://business.scope.org.uk/?p=2447) asks for the main points summarized at the top, and Scope's guidance on the same page recommends lines of 60 to 70 characters. W3C's low vision draft explains that [full justification opens gaps between words](https://www.w3.org/TR/low-vision-needs/) that make a line hard to follow.

## Overlays are detected and reported, never recommended

If a page loads a known accessibility overlay or widget, the report says so as a finding for the site owner. No tool suggests an overlay as a fix.

- NFB [Resolution 2021-04](https://nfb.org/resources/speeches-and-reports/resolutions/2021-resolutions) says overlays cannot supply image descriptions that depend on context, can mark text as a heading when it is not one, and can misread tables. It does not reject the technology outright. It demands that users be able to tell an overlay is present, switch it on or off, and reach its provider.
- ACB [Resolution 2021-09](https://www.acb.org/2021-resolutions) says overlays create a separate and often inferior experience for blind and low-vision users.
- Makati, Tigwell and Shinohara surveyed and interviewed blind and low-vision web users for a 2024 study. As [summarized by a co-author's research center](https://create.uw.edu/accessibility-overlays-can-make-websites-less-accessible), as many as 42% of survey respondents stopped using sites that had overlays, most often because the site had become less accessible. Of 34 people who rated an overlay's effectiveness, 3 said very effective, 7 somewhat, 8 not very and 16 not at all. The paper itself was not read.
- Connor Scott-Gardner, a blind screen reader user, [tested one overlay in 2021](https://catchthesewords.com/do-automated-solutions-like-accessibe-make-the-web-more-accessible/). With it switched on, every header in a table was announced as a level 2 heading, which broke heading navigation on the page.
- In an [AppleVis thread from September 2024](https://www.applevis.com/comment/175080), one poster could not finish booking a flight until she turned the overlay off. One poster disagreed and found an overlay on a landlord's portal helped a little.
- The [Overlay Fact Sheet](https://overlayfactsheet.com/en/), whose signatories call for overlays to be removed, listed 1,048 signatories when counted on November 27, 2026.
- The [FTC order against accessiBe](https://www.ftc.gov/news-events/news/press-releases/2025/04/ftc-approves-final-order-requiring-accessibe-pay-1-million) is described above.

## Page speed: lab numbers, editor-level advice, no accessibility claim

The speed check reports lab measurements and labels them as lab. Its advice is limited to what an editor controls. The tools do not say that a slow page is an accessibility failure.

- Google's [Core Web Vitals thresholds](https://web.dev/articles/vitals) are: largest contentful paint good at 2.5 seconds or less and poor above 4 seconds; cumulative layout shift good at 0.1 or less and poor above 0.25; interaction to next paint good at 200 milliseconds or less and poor above 500 milliseconds. Google judges a page at the 75th percentile of real page loads. One lab run on one machine cannot say whether a page passes, which is why the numbers are labeled.
- Field data has to come from elsewhere. The [Chrome UX Report API](https://developer.chrome.com/docs/crux/api) serves a 28-day rolling average and is limited to 150 queries per minute per Google Cloud project. Google's [PageSpeed Insights API documentation](https://developers.google.com/speed/docs/insights/v5/get-started) says it plans to stop including that real-world data.
- What an editor controls: the [Web Almanac 2025 page weight chapter](https://almanac.httparchive.org/en/2025/page-weight) puts the median home page at 2.86 MB on desktop and 2.56 MB on mobile, with images the largest share. Google's [guidance on embeds](https://web.dev/articles/embed-best-practices) says lazy-loading a YouTube player saves about 500 KB on first load. The [Web Almanac 2025 CMS chapter](https://almanac.httparchive.org/en/2025/cms) reports that 45% of WordPress sites pass Core Web Vitals on mobile.

The evidence does not support a claim that slow pages hit disabled visitors harder. No study was found that measures assistive technology against page weight, and nothing was found on the cost of data for disabled users. What can be said is narrower:

- Disabled adults in the United States are less likely to own some devices. A [Pew Research Center survey of 1,502 adults (2021)](https://www.pewresearch.org/short-reads/2021/09/10/americans-with-disabilities-less-likely-than-those-without-to-own-some-digital-devices/) found that 62% of adults with a disability own a desktop or laptop against 81% of those without, and 72% against 88% own a smartphone. Home broadband, at 72% against 78%, was not a statistically significant difference. 15% against 5% say they never go online. Pew says nothing about the age or speed of the devices people do own.
- In the overlay study summarized above, blind and low-vision respondents gave [slow or buggy pages](https://create.uw.edu/accessibility-overlays-can-make-websites-less-accessible) as one reason for leaving sites. That is about one added script, not page weight in general.
- Marcy Sutton [described in 2016](https://www.marcysutton.com/accessibility-and-performance) how heavy scripts delay keyboard input and screen reader use while a page loads. She also wrote that she knew of no method for measuring the performance of the accessibility tree.
- The [AppleVis blog post's](https://www.applevis.com/comment/144830) complaint about clutter is a cost of heavy pages that speed metrics do not capture. It is reported as a content finding, not a speed finding.

## Legal dates come from one data file

Any tool that mentions a United States compliance date reads it from `data/legal-dates.json`, which records the document each date was read from. A date is corrected in one place.

The file holds two rules. Both set WCAG 2.1 Level AA as the standard.

| Rule | Who it covers | Comply by | Date before the extension |
|---|---|---|---|
| ADA Title II web and mobile app rule, US Department of Justice, 28 CFR 35.200 | State and local governments serving a population of 50,000 or more | April 26, 2027 | April 24, 2026 |
| | Governments serving a population under 50,000, and special district governments | April 26, 2028 | April 26, 2027 |
| Section 504 web and mobile app rule, US Department of Health and Human Services, 45 CFR 84.84 | Recipients of HHS funding with 15 or more employees | May 11, 2027 | May 11, 2026 |
| | Recipients of HHS funding with fewer than 15 employees | May 10, 2028 | May 10, 2027 |

- The Title II dates come from [91 FR 20902, FR Doc. 2026-07663](https://www.federalregister.gov/documents/full_text/text/2026/04/20/2026-07663.txt), published April 20, 2026. State and local governments include public schools, community colleges and public universities.
- The Section 504 dates come from [91 FR 25496, FR Doc. 2026-09266](https://www.federalregister.gov/documents/full_text/text/2026/05/11/2026-09266.txt), published May 11, 2026 and effective May 7, 2026. This rule covers organizations that receive HHS funding, public or private, which includes many hospitals, clinics, colleges and universities.
- Both documents are interim final rules, and each has already moved its dates once. The dates can change again.
- The file was last checked on November 27, 2026 by reading the Federal Register's published text of each document and searching the Federal Register for later rules that touch the same sections. The eCFR and court dockets were not checked.
- Neither extension removed an existing duty. The Americans with Disabilities Act required accessible services before the Title II rule and still does. Section 504's other duties did not move, and organizations that receive federal money have had to give people with disabilities equal access since 1973.
- Blind people's organizations do not treat the extension as a reprieve. NFB [Resolution 2026-14](https://nfb.org/resources/speeches-and-reports/resolutions/2026-resolutions) condemns the Title II delay.

## What we could not check

Sources that could not be opened:

- Reddit. Every attempt to reach it failed, so nothing from r/Blind, r/accessibility, r/disability, r/deaf or r/lowvision is reflected here.
- The Makati, Tigwell and Shinohara paper itself (https://doi.org/10.1145/3663548.3675650). The overlay figures above come from a co-author's summary page.
- A Consumer Reports article on automatic captions, and a first-person account of animated images blocking reading. Both returned an access error.
- The British Dyslexia Association style guide, which could not be located. Dyslexia Scotland's guide was used instead.
- A talk by Léonie Watson on performance and a TPGi article on low-vision access. Both links now redirect elsewhere.
- The video of screen reader users behind the OpenText blog post.
- The American Council of the Blind's 2024 comments to the US Access Board on AI. No ACB resolution on AI image descriptions was found.
- The PDF Association's page on PDF/UA-2, and a Government of Canada blog post on reading grade level and comprehension.
- NFB Resolutions 2021-17 and 2026-08, of which only the titles were read.

Sources seen only as search-result snippets, and left out of the evidence above for that reason:

- Apple forum threads reporting that VoiceOver reads the text of tagged PDFs and ignores their headings, lists and tables. If true, a well-tagged PDF still reads worse than HTML on Apple devices.
- A description of a publisher's former request process for accessible copies and how long it took.
- A National Association of the Deaf advocacy paper on captions in schools, and coverage of a deaf video maker's campaign against uncorrected automatic captions.
- A 2022 study on animated interface elements and autistic participants.
- Browser bug reports of screen readers hanging on very large pages.
- A US health agency's note that readability formulas cannot tell whether readers know the words used.

Claims that rest on one source:

- Drafts avoid interpretation: one forum thread.
- "Decorative" is not the default for photographs: one author, writing in 2011.
- The time a long alt text takes to hear: one practitioner's test.
- The price of Acrobat Pro: the figure in the NFB resolution. Adobe's own pricing was not checked.
- The overlay abandonment and effectiveness figures: one study, read through a summary.
- AI-assisted alt text rated higher than human-only: one preprint with 12 participants.
- The 57.38% figure: one vendor's own audit data.
- New-tab links and page clutter: one user story and one blog post.

Other limits:

- The low vision survey is from 2018, the motor disabilities survey from 2013 and the GDS tool test from 2017.
- No first-person source was found on "available on request", and none from people with motor disabilities beyond the 2013 survey. First-person accounts from people with ADHD or autism were not read.
- No source read speaks about university or department websites specifically. Which problems an editor controls and which a developer controls is the researchers' own mapping.
- The W3C cognitive accessibility note and Adrian Roselli's collection of court complaints about overlays were read only in part during the research. The two statements cited from the W3C note were later confirmed in its text.
- Some figures in the research notes had no source link and are left out: the viewport width used for the reflow step, the identification of PDF/UA-2 as an ISO standard, and the respondent and interview counts for the overlay study.
