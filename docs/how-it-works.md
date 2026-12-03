# How Faded People works

## The loop

The wall holds one picture, 768 by 1024 pixels. Every step does the same thing:

1. If a person is on the mark, the camera's picture of them is drawn over the wall's picture at 30% strength.
2. The picture goes to the image model with the prompt "a photograph of a person" and a strength of 0.25, a
   setting at which the model keeps most of what it is given.
3. The model's answer becomes the wall's picture, and one more slot is added to the row.

Nothing else moves the picture. With nobody on the mark, step 1 is skipped and the model is redrawing its own
output, generation after generation.

## What the model does to a person

Measured on 3 December 2026 with four invented portraits (one woman, two men, one pair of friends), sixteen
generations each:

- By generation 4 the background has started to break up and the clothes have a texture they did not have.
- By generation 8 the change is plain from across a room: the background is coloured fragments.
- By generation 13 the face has come apart.

All four went the same way. The colours of the fragments come from the picture itself: a white room breaks into
pale scraps, a brick wall into red stripes.

The strength decides the kind of change. At 0.25 the errors pile up as noise, which is the look this piece uses.
At 0.4 and above the picture stays clean and the model swaps the person for a different one within a few
generations.

One redraw takes about three seconds from request to answer, of which the model itself takes about half a second.

## Stepping in

Step 1 is what brings a person back. At 30% per step the wall's picture is clean again after about six steps,
roughly half a minute. For the first two or three steps the row shows something in between: the last person's
fragments with the new person's outline coming through them.

While the person stays on the mark, each step mixes in a new camera picture, so the wall follows them if they move.
When they leave, their last picture becomes generation 0 of a new row and the fading starts again.

## The row on the wall

The row has between 6 and 12 slots, depending on the shape of the screen. Generation 0 is always in the first
slot and the newest picture in the last filled slot. When there are more generations than slots, the slots
between show generations spread across the row, so the whole way from person to fragments is on the wall at any
moment. The browser keeps at most 240 pictures of a row; past that it drops every second one. Each slot is labelled with its generation number, or "here" for a picture made while someone was
on the mark.

The band under the row says how long ago the last person stood there and how many generations the model has
drawn without one.

## The model's content check

The model has a content check that stops some pictures and returns a black frame in their place. It stops broken
pictures of clothed people fairly often: in one recorded stretch of 24 steps it stopped 12 tries. A black frame
would end the row, since every later generation would be drawn from black.

The server asks the model again when a picture is stopped, up to three tries; the model picks a new random seed
each time. If all three are stopped, the wall keeps its picture and tries again at the next step. The content check stays on.
The setup panel says when the last picture was stopped, and when the model service is not answering.

## When nobody comes

After 150 steps without a person (about ten minutes) the wall stops calling the model and the band says it is
resting. A step counts whether or not the model answered, so a picture the content check keeps stopping, or a
model service that is down, cannot keep the wall calling all night. The first person on the mark starts it again.
The number is the `rest` setting.

## Finding the person

A face detector looks at the camera about seven times a second. A person is on the mark when their face is
inside the strip in the middle of the frame and is tall enough in the frame, which is how the piece tells someone
standing on the mark from someone walking past behind it. If several faces are on the mark, the largest one is
used. The picture sent to the model is an upright crop of the camera frame centred on that face.

If the camera stops or is unplugged, the person counts as gone two seconds later and the setup panel says the
camera stopped.
