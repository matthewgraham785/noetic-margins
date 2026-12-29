# Noetic Margins | Academic portfolio

**Matthew Graham** · Creator and developer · MG Design

Human-Centered AI · Python · PySide6 · [Contact](mailto:hello@mgdesignexcellence.com)

I wanted to learn Python, so I picked something I needed as I started
reading academic papers. My first goal was simple: add a paper to a list
and find it again. I started in the command line and kept building until
I could open a PDF on my laptop and take notes right beside it.

## Practicing how to read a paper

One of the first problems I ran into was a question my own app asked me.
I was adding a paper to my reading list and it wanted to know the main
finding. I hadn't read it yet.

That made me think about what I could answer at each stage. Before I read,
I can say why I picked the paper and what I hope to learn. While I read,
I want a place to jot down a question without losing my page. When I finish,
I want to explain the finding in my own words and decide what I still need
to understand.

Those are the habits I'm trying to develop as I prepare for graduate study
in Human-Centered AI. I built the notebook to give myself a place to practice
them. I can choose to share my notes later, but the app doesn't call an AI
service or write the review for me.

## Decisions I made while testing

| What I noticed | What I changed | How I checked it |
|---|---|---|
| A full review asked for answers I didn't have when adding a paper. | I separated Discovery, the Reading Journal and Final Review. | I changed a paper from To Read to Reading and checked that the Discovery answers were still there. |
| I had to look for the status control inside Edit Paper. | I put it in My Library and Paper Details. | I tried both controls. Automated checks also verified that sorting still updated the intended paper. |
| After tabbing to a button, I expected Enter to activate it. | I added a shared keyboard handler for focused push buttons. | I tried Enter on Windows. Automated checks covered Return, keypad Enter and Space. |

## How I taught myself Python with AI

I asked Codex to explain the goal in plain English, show me the Python,
and let me put it into VS Code and try it. When something broke, I could
bring back the error and ask what I had misunderstood.

One error read `'list' object has no attribute 'get'`. I'd passed the whole
library, `papers`, to a function that needed one paper, `paper`. The names
differed by one letter, but the function needed a dictionary so it could
look up a saved answer. That gave me a concrete reason to understand the
difference between a list and a dictionary.

As I got more comfortable, I asked to group familiar steps together and
spend more time on new concepts. I also wanted to know whether the program
would work outside VS Code. I tested the Windows installer on my laptop,
added a paper, attached a PDF and saved notes.

## My role and development assistance

I chose the problem, designed the workflow, implemented features in VS Code,
tested the application and reviewed changes. I used OpenAI Codex for
instruction, code I incorporated, debugging, tests and documentation.
I also delegated specific work directly, including regression tests,
packaging and licensing research. I usually handle Git commits myself.
For the public release, I asked Codex to make and push some commits on
my behalf and publish the Windows preview on GitHub.

For technical review, see the [desktop interface](main.py),
[shared library logic](paper_library.py), [recovery tests](tests/),
and [development disclosure](README.md#how-im-learning-python).

[Noetic Margins 2.0 Preview 2](https://github.com/matthewgraham785/noetic-margins/releases/tag/v2.0.0-preview.2)
is available as a public prerelease for Windows 10 and 11 (64-bit).
The release page includes the installer, setup instructions and checksums.
