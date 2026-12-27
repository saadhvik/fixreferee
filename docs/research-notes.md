# Research notes

Checked on 2026-12-26 against the original pages.

**DataTrace** (Kwok, Lin, Luo), [arXiv 2611.18926](https://arxiv.org/abs/2611.18926)

- The best model, `gpt-5.6-sol`, scored 0.688 on root cause and 0.586 when it also had to inspect
  enough evidence. Both figures are in the paper and on its site.
- The abstract gives a mean root-cause accuracy of 48% across seven proprietary models. Quote both,
  or the result looks better than it is.
- Its [GitHub repository](https://github.com/HKUSTDial/datatrace) shows an MIT licence.
- Its paper says the benchmark uses synthetic records, so this project will not use its data.

**Passes Every Check, Still Wrong** (Parikh, Saraiya),
[Zenodo 24182066](https://zenodo.org/records/24182066)

- Code is Apache 2.0; data descriptions, run records and logs are CC BY 4.0.
- Its payment data comes from a generator, so this project will cite it but not use its data.
- It already includes a sandbox and a verifier agent. It is the closest prior work, and FixReferee
  must say clearly what it adds.
