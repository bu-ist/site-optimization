# Where it runs

The checks are programs that run on a computer, start a browser, and visit your site. So
what works depends on where Claude runs programs for you.

| Where you use Claude | What works |
|---|---|
| **Claude desktop app, Code tab**, on your own Mac, Windows or Linux computer | Everything. This is what the instructions assume. |
| **Claude Code in a terminal** | Everything. |
| **Cowork** in the desktop app | Not tested yet. See below. |
| **Chat on claude.ai or the mobile apps** | Not supported in this version. See below. |

## Code tab and terminal

Programs run on your computer with your network connection, and use the Chrome or Edge you
have installed. Tested on macOS. Windows and Linux are supported by design and have not had
the same amount of testing yet; if something fails there, please
[tell us](https://github.com/bu-ist/site-optimization/issues).

Code sessions that run in the cloud, in WSL on Windows, or over SSH on another computer
behave differently: the programs run on that other machine, which needs Python and a
browser of its own.

## Cowork

In Cowork, Claude runs programs inside a virtual machine, not directly on your computer.
Two things follow:

- The virtual machine reaches only the websites your network settings allow. On Team and
  Enterprise plans an administrator sets this for the organization. If your site is not
  allowed, the checks cannot read it.
- The page checks, the alt-text review and the page-speed check need a Chrome or Edge
  browser where the program runs. Whether Cowork's virtual machine has one has not been
  tested.

The broken-link check, the PDF check and the accessibility-rules skill need only Python, so
they are the most likely to work there when the network setting allows your site. Treat all
of this as untested until this page says otherwise.

## Chat on claude.ai

Chat runs programs in a sandbox that has no browser and, on most plans, cannot reach
ordinary websites. The skills in this plugin also share one library, so a single skill
uploaded as a ZIP file is missing part of what it needs. Use the Code tab.

## If your organization manages Claude

An administrator can install the plugin for everyone, so nobody has to add a marketplace.
The same administrator controls which websites programs may reach.
