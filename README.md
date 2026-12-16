# Faded People

A wall piece about what a generative model does to a person when no person is there.

An image model keeps redrawing its own last picture of whoever stood in front of the wall. Each redraw is a little
wrong, the next redraw copies the mistake, and within a minute the person has broken into fragments. When
someone stands on the floor mark, the camera's picture of them is mixed in at every step, and they grow back out of
what is left of the person before them. When they walk away, they start to fade too.

The wall shows the whole row at once: the last person as they were on the left, the model's picture of them now on
the right, and the generations between.

![The wall with nobody there: sixteen generations, left to right](docs/wall-alone.jpg)

![Someone has stepped onto the mark: they appear at the right, out of the last person's fragments](docs/wall-stepping-in.jpg)

## See it

The recorded run plays in a browser at https://tony-workbench.github.io/generative-ai-faded-people/.

To run it yourself you need Python 3.10 or newer. Nothing else is installed.

1. Download this repository and open a terminal in its folder.
2. Start the server:

   ```bash
   python3 server.py
   ```

3. Open http://127.0.0.1:8040/ in a browser.

With no key set, the wall plays a recorded run: pictures made earlier by the same model with the same prompt and
strength, at a smaller size. Two people take turns, and the band at the bottom says "Recorded run". The people in it were invented by an image
model; they are not photographs of anyone.

## Run it live

Live, the model redraws the picture every few seconds and the camera decides when a person is mixed in.

1. Get an API key from [fal.ai](https://fal.ai). Every redraw is one paid call to the model.
2. Put the key in the environment of the terminal that runs the server, then start it:

   ```bash
   export FAL_KEY=your-key
   python3 server.py
   ```

3. Open http://127.0.0.1:8040/ in Chrome and allow the camera.
4. Press **S** to open the setup panel. It shows the camera, two yellow lines, whether a person is seen, and
   whether the model is answering.
5. Press **F** to fill the screen.

The key stays in the server. The page never receives it. Any program running on this computer can ask the server
for a redraw, so run the live wall on a computer you do not share.

## Set it up in a room

1. Put a mark on the floor about 1.5 m in front of the camera.
2. Open the setup panel (**S**) and aim the camera until the face of a person on the mark is between the two
   yellow lines and the panel says "on the mark, hold still".
3. Print the sign and put it beside the mark: open http://127.0.0.1:8040/sign.html and print it.
4. Close the panel and fill the screen (**F**).

A person counts as "here" after they have stood on the mark facing the wall for three seconds, and as gone two
seconds after their face leaves the lines.

Settings go in the address, for example `http://127.0.0.1:8040/?near=0.08&rest=300`:

| Setting | Default | What it changes |
|---|---|---|
| `zone` | `0.4` | Width of the strip between the yellow lines, as a share of the camera frame. |
| `near` | `0.12` | How tall a face must be, as a share of the frame, to count as on the mark. Lower it if the mark is far from the camera. |
| `rest` | `150` | Steps without a person after which the wall stops calling the model. It starts again when someone steps in. |
| `pause` | `1000` | Milliseconds to wait between redraws. |
| `recorded` | off | Add `?recorded` to play the recorded run even when a key is set. |
| `pace` | `2200` | Milliseconds per picture in the recorded run. |

The server answers this computer only. To show the wall on another screen in the room, run the browser on the
computer that runs the server and connect that computer to the screen. `python3 server.py --port 9000` uses
another port.

## What happens to a visitor's picture

- The face detector runs in the browser. A camera picture leaves the browser only while a face is on the mark.
- A person counts as on the mark after three seconds. From then on, one picture every few seconds goes through
  the server to the image model at fal.ai, which sends back its redraw. fal.ai's own terms cover what it does with
  pictures it receives.
- The picture sent is an upright strip of the camera frame around the person's face. Anyone standing behind them
  inside that strip is in it too.
- When one person steps off and another steps on within two seconds, the wall treats them as one visit, so the
  second person is drawn without a three-second wait.
- After a person leaves, the model's own redraws of them keep going to fal.ai, one per step, until the wall
  rests. The first few still look like the person.
- The server writes nothing to disk and logs no requests. The pictures on the wall live in the browser's memory
  and are dropped as newer ones replace them.

## How it works

[docs/how-it-works.md](docs/how-it-works.md) has the loop, the numbers measured while building it, and what
the model's content check does to the row.

## Checks

```bash
python3 -m unittest discover tests
```

runs the server checks with a stand-in for the model. `tests/check_wall.py` opens the wall in a headless browser,
for the recorded run and for a live run with a video file in place of the camera; it needs Playwright (`pip install playwright`) and Chrome.

## What it is built on

- The image model is `fal-ai/fast-lightning-sdxl/image-to-image`, called over fal.ai's API.
- The face detector is MediaPipe's BlazeFace model (Apache 2.0). Its files are in
  [web/vendor/mediapipe](web/vendor/mediapipe/README.md) and are served by the wall itself, so the page loads
  nothing from another site. The live wall needs the internet only to reach the image model; the recorded run
  needs none.

## License

MIT. See [LICENSE](LICENSE). It covers the code and the pictures in `web/recorded` and `docs`, which were made by
image models for this piece and show nobody real. The MediaPipe files in `web/vendor/mediapipe` keep their own
Apache 2.0 licence.
