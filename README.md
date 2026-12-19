# Fuzzy Wand for Krita

A Procreate-style magic wand with live selection previews.

hello! heres some human written text so you can still feel theres an actual human being on the other side. this was made with the help of deepseek 1214 and gpt 6.3 astra, i tested it with my stylus on kamvas 16. this was a very distant dream of mine as i tinkered with krita scripting before but never continued beyond some simple actions. rn its a bit surreal that its now possible to just make the plugins without even needing to know how to code. even in the advent of ai, i still love painting so i tested if i (with the help of ai) could make a plugin that made painting more fun. i know next to nothing about maintaining and accepting prs or issues or whatever but im sure ai would probably help me with that.

## Selecting the sun and its reflection

Start with a tap on the orange in the sun. Move right to increase **Fuzziness** and watch the reflection in the lake appear in the selection. Hold **Ctrl** and move right to sharpen the edges, then tap again to confirm.

![Fuzzy Wand selects the sun and its reflection. Adjust Fuzziness and Sharpness, then use LMB or Enter to confirm.](docs/fuzzy-wand.gif)

In both previews, white is fully selected, gray is partially selected, and black stays untouched.

*Offscreen demo using the plugin’s actual controls and selection mask. The example canvas and marching ants are simulated.*

[View the original canvas](docs/canvas.png) · [View a still of the controls](docs/preview.png)

**Beta · Target: Krita 5.3.4 with Python enabled (PyQt5 desktop) · 8-bit RGB**

## Install

1. [Download Fuzzy Wand 0.1.0 beta 1](https://github.com/rexelbartolome/krita-fuzzy-wand/releases/download/v0.1.0-beta.1/Fuzzy-Wand-0.1.0-beta.1.zip). Keep it zipped.
2. In Krita, choose **Tools → Scripts → Import Python Plugin from File…** and select the ZIP.
3. Enable **Fuzzy Wand** when prompted, or under **Settings → Configure Krita → Python Plugin Manager**. Restart Krita.
4. Open an 8-bit RGB image and press **Ctrl+Alt+W** or choose **Tools → Scripts → Fuzzy Wand**.

To change the shortcut, search for **Fuzzy Wand** in **Settings → Configure Krita → Keyboard Shortcuts**. If you already assigned a shortcut, Krita keeps your custom binding.

No Ten Scripts setup, pip installation, or network connection is required.

## Use

Click or tap a pixel to begin. The blue box marks the part of the image enlarged in **Local Area**. Previews follow horizontal canvas mirroring.

| Input | Effect |
| --- | --- |
| Move left / right | Adjust Fuzziness: lower for closer color matches, higher to include more colors |
| Ctrl + move | Adjust Sharpness, from soft (0) to nearly binary (100) |
| Hold Shift | Slow either adjustment |
| C | Switch between global and contiguous selection |
| L | Sample all visible layers or the active layer |
| M | Cycle replace, add, subtract (or use R, A, S directly) |
| Left mouse button (LMB), Enter or stylus tap | Confirm |
| Right-click or Esc | Cancel |

## Settings

Open **Tools → Scripts → Fuzzy Wand Settings…** to set how each selection starts. With **Remember sharpness** checked, the last confirmed value becomes the next starting value. Fuzziness always starts at your configured value. **Shift speed** is a percentage of normal speed. **Restore Defaults** takes effect when you click **OK**.

![Fuzzy Wand settings](docs/settings.png)

## Beta notes

- Intended for 8-bit RGB images and layers. The color comparison includes alpha. Contiguous uses four-connected neighbors.
- The first contiguous calculation can pause Krita on large images. Results are cached for that selection. NumPy accelerates some operations if already available.
- The selection outline refresh uses Krita's Invert Selection action twice and may add undo steps. Test on a copy before relying on it for production work.
- The ZIP has been checked with Krita's plugin importer. Automated tests simulate the document API. Physical tablet behavior, live canvas focus, and other operating systems still need validation.

## Build and test

Run `python build.py` from this folder to create the installable ZIP in `dist/`. For the offscreen smoke test, use desktop Python with PyQt5 and run `python test_plugin.py`. Add `--screenshots` to regenerate the settings and controls screenshots. No live document is opened.
