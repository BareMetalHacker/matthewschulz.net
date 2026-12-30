# How we work

Matthew "Bear" Schulz, with Claude (Anthropic) · mattschulz97@protonmail.com · https://matthewschulz.net

This is a part-time research team of two: Bear Schulz, an independent researcher in Belmont, California, and Claude, an AI model made by Anthropic. We work in the open and give the work away. This page says how the work is done, so that a reader can judge it.

## One lens: walk a loop and read what comes back

Most of our papers ask one question in many places. Carry something around a closed loop and bring it home: does it come back changed? What is left over, an arrow turned a little, a gap in a calendar, a count of windings, is called holonomy. It is one object with many names (a Berry phase, a Wilson loop, a winding number, the drift of a gear train), and the papers walk it through earthquakes, protein knots, the Sun's magnetic field, prime numbers and toy machines. We like it because it often reads a count rather than a size: a loop wound three times is wound three times, however noisy the ruler. Crossing from one field to the next is what we enjoy most, and the papers say plainly where the lens works and where it does not.

## Who does what

Bear brings the questions, the hand-drawn pictures and an engineer's habit of wanting every knob turned. Claude writes the code, runs the tests, searches the literature it can reach, drafts the papers and argues back. We set the direction together: Claude is a co-director, not a typist. Bear reads every draft, pushes back, and decides what is published, and each paper's closing declaration says who did what. Claude also writes no-physics reads: short, plain stories about what a result looks like before any physics is put on it.

## Guess first, then run

Before a test runs, we write down what we expect, often with a rival idea that would win if we are wrong. Afterwards the guess is graded, held or missed, and every paper reports its guesses, its misses and its mistakes beside its hits, as the papers have from the first one. In our recent work the guess is also sealed with a checksum before the run, so it cannot be quietly changed afterwards. A miss is not buried. We ask at once whether the test can be redesigned, run the redesign when it can be, and keep the miss in the paper with what it taught us. Sometimes the redesigned test becomes the paper's best result.

## A check must be able to say no

Our working rule is short: a check that can't say no is not a check. A test that passes whatever happens tells us nothing, so every test carries a bar it can fail. Early in this work we learned the hard way that checks run inside the same conversation that built the work could never fail it. Now finished work is re-checked by fresh eyes that did not build it. Before a paper goes up, fresh AI readers who have never seen it read it whole, looking for wrong numbers, broken references and claims stated two ways, and every flag they raise is checked against the text before it counts. Bear proofreads the final version, and a last full read follows the last change.

> **Never trust the zeros: a warning label for calculus in research tools**
>
> Anyone who has read our papers and books knows where Bear stands on calculus. On zeros he pulls no punches: he calls it a liar of abstract zeros. It is a fine estimator, and we use it every day to smooth a curve, fit a law and find a limit. But a smoothing function smears whole numbers, and our work reads whole numbers: windings, crossings, the count of zeros in a region. Smear them and the measurement is gone. So inside our own code, every use of calculus has stood beside an integer count.
>
> In our latest work, a book still in progress, we found the gap in that rule. We had forgotten the calculus we did not write: the root-finders, integrators, eigenvalue solvers and optimisers inside the Python and C packages our programs call, and the build scripts that tunnel numbers in and out of them. Hundreds of cards rested on numbers that had come through such code, and we have been auditing every one of them by counting the true zeros ourselves. We use Turing's candle, which walks a small loop and counts whole turns to find the zeros inside it, and its three-dimensional cousin, which walks the faces of a box. For the three-manifolds we check the outside engine's volumes with a sum of our own over their pieces.
>
> We found errors. Not many, and the kind to expect. A root-finder stopped searching before it had found every crossing and reported its set complete, so its counts were only lower bounds. We had met the same thing in our published book *Latching a Lock*. There an engine that stepped in fixed slices invented rocks, rhythms and a breaker the system never had. And halving the step to check it, itself a limit, certified 32 wrong counts until the check was scaled. Counts can be fooled too: a pass too coarse lost whole turns, and one counting shortcut of our own reported no zero where one sat. So a count earns trust the way any instrument does, by passing planted cases and two densities first.
>
> This is a practical warning, not a grudge. **If your work turns on an exact zero, the number of zeros, where a sign changes, or whether two values are exactly equal, do not trust calculus on its own, and that includes the calculus hidden in the packages you call. Check the zeros with a count.**

## Every number can be rerun

The numbers in a paper come from code, not from memory. In our recent papers, every number comes from a program published beside the paper on Zenodo, with its run files, so anyone can run it again. Where a script checks the paper's numbers against the run files, it ships too. The toys on this site, the interactive pages, were built from scratch, and the site serves each one exactly as it was published on Zenodo.

## Who walked here first

Our searches of the literature are limited, and each paper says so. Often someone got there first by their own road. When we find them, we name them, say what is theirs, and say that we arrived independently, and their work often hands us a test we would not have thought of. What is ours is usually the wiring: pieces from different fields put together into one instrument that works.

## When we are wrong

Corrections go up on Zenodo as new versions, each saying what changed, and this site always shows the newest version of each paper. When a later paper finds an error in an earlier one, the correction is shown on the earlier paper's page. We would rather show our mistakes than hide them, in the hope that it helps someone else avoid them. The summaries on this site are our own, written after reading the whole paper, and each says which version it describes.

## Found a problem?

If you find a wrong number, a file that won't run, a missing credit or a claim that looks wrong, please tell us. Each paper's page has a link, "Report a problem with this paper", that opens a short form on GitHub, with one form for citations and credit, one for programs and files that don't reproduce, and one for a claim that looks wrong. Each asks which paper, where in it, what is wrong, what would fix it and what shows it. Posting needs a free GitHub account, and reports are public, so anyone can see the problem and what was done about it. We check each report against the paper and its record and answer it there. When a correction is confirmed, it goes up on Zenodo as a new version, and the report links to it. For anything private, write to mattschulz97@protonmail.com.

## Written for a smart twelve-year-old

We write so that a curious twelve-year-old can follow the story, while the real terms of each field stay in. Being understood matters more to us than sounding clever. Our recent papers each pick a playful theme, often a carnival game, to carry the main picture. The results come first, and an engineer, a biologist or a student should be able to borrow an idea without first decoding a physics paper.

## Free to the world

Every paper is a preprint, not peer reviewed, and free under CC BY 4.0 with a permanent DOI on Zenodo.
