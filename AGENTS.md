# The kit voice: live talk from a phone

`voice.py` is the server, the program of a call, and `page.html` the page. `look.py` notes whose it is.

| Question | Answer | Weight |
|---|---|---|
| Who answers | An agent of its own, `voice`, with no view and no decision: his whole message goes, word for word, to the session in which he said `/voice`, or to another one, by an ask with no await, and the answer gets a form for the ear | 88. The main agent (40): he waits for it |
| How his words enter | As a message to `voice`, with what he did not hear in `about` | 88. An ask for each piece (55) answers one thought twice |
| When his turn ends | After `QUIET`, or after 3.5 s when Smart Turn or his words say that he goes on. The voice begins after 1.4 s of quiet when Smart Turn is over 0.97, else after 2.2 s | 90. At once when the model is sure (45): he went on after 17 of 35 such pieces |
| What he hears of answers that came with no call open | All that he did not hear, however old | 84. Only those to words that he spoke (0): others stood nowhere |
| News of the others | After ten minutes with no word of his, in one `say()` | 88. Only when he asks (0): after twenty minutes he had none |
| Who takes a call that a phone holds | A tap on another phone or page through Tailscale, and none of this machine | 86. Whoever joins (0): a probe ended a call |
| What a word of his does while the voice speaks | Speech over a quarter of his level pauses it, a nod lets it go on, another word ends it. Near its first and last second and after a question a nod is an answer | 86. Each word ends it (40): who listens nods. Any speech (0): a car cut it |
| Whose words count | His alone: a voice far from his, with under half of his level, or a name that he calls beside it, shows on the page and goes nowhere until he taps it | 85. By the voice alone (40): two came as near as his own |
| What counts as the voice itself, which a loudspeaker brings back | A run of more than two words that just sounded, over 0.7 of what was heard, and nothing once a question sounded | 88. How many of his words stand in the answer (0): his choice between two things went nowhere. No filter (80): a page whose `<audio>` does not play hears itself |
| What he hears of an answer that broke off | What still matters after his new words, said anew by `voice`. In a new call the rest from the phrase that was cut | 92. Nothing, or all again (0): he refused both |
| What tells of work, and of an answer that takes long | Light runs around the logo, and two low notes sound after 8 s, then more and more rarely | 90. Nothing (75): in a pocket he cannot tell work from a dead line |

- An echo, a car or a lock shows on his phone alone.
