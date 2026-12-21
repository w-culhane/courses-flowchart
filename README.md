![Undergraduate courses flowchart](https://wculhane.com/doc/courses_undergrad.svg)

![Graduate courses flowchart](https://wculhane.com/doc/courses_grad.svg)

Course data lives in `data/`; colors, course order, and layout limits live in
`layout/`. After editing course data, run `make check-layout`. If it fails, run
`make tune NAME=courses_undergrad` to search for a better course order, then look
over the result.
