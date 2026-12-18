# Calm Web

A Chrome extension that hides web content before you read it, using Google's Gemini Decisions API (`gemini-decision-2`) to judge each piece of text and each image.

Two modes:

- **Hide what I don't want** (default): hides negative, sarcastic, low-substance and loaded content, plus anything matching your rules (advertising, complaining, accusations, politically charged, and so on).
- **Show only what I want**: hides everything except content that clears a high bar for being insightful and good-natured.

## Install

1. Open `chrome://extensions`, turn on Developer mode, click **Load unpacked** and pick the `extension/` folder.
2. Give it a Gemini API key: paste it into the popup, or run `./setup-key.sh` to copy it from `~/GEMINI_API_KEY` into `extension/local-key.json` (ignored by git).

## Layout

- `extension/` – the extension. Questions, thresholds and default rules live in `questions.json`.
- `test/` – calibration scripts and headless-Chromium checks (Python 3). They call the real API and need the key.
- `DECISIONS.md` – every implementation decision made so far, and open questions.

## Test images

The `wm_*` files in `test/img/` come from Wikimedia Commons, shrunk to 500px; the part of each name after `wm_` is the Commons file name, and the author and licence are on that file's page at `https://commons.wikimedia.org/wiki/File:<name>`. `text_screenshot.png` is a screenshot of this project's own demo page.

Three more test cases (`accusation_tweet.png`, `labelled_meme.png`, `shock_meme.png`) are screenshots of other people's posts and are not in the repository. Without them, `test/demo.html` shows two broken images and `image_calibrate.py` checks seven images instead of ten.
