# Contributing to Venom-AI

Start with a fresh checkout and the README setup. Use synthetic data and an isolated test directory. Do not use bot tokens, provider keys, chat IDs, customer conversations, payment records or tunnel URLs.

1. Create a topic branch for one change. Include a small regression test.
2. Run `python -m unittest discover -q`. For UI changes, also check a narrow mobile viewport and a desktop browser.
3. Review `git diff --cached` locally. Explain the expected behavior, test environment and any limitations in the pull request.
