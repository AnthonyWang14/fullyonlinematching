# Fully Online Matching with Stochastic Arrivals and Departures

Run one numbered figure at a time. The script generates the instances, evaluates the policies and saves three plots, one for each panel **(a)**, **(b)** and **(c)**. We used OpenAI Codex to refactor the code.

## Setup

The experiments were tested with Python 3.9.6. Use a Gurobi license that supports the model sizes you run. From the repository root on macOS or Linux, create an environment and install the dependencies.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run a figure

```sh
python script/run.py --figure 3
```

Open `output/figure-3/` for `figure-3a.pdf`, `figure-3b.pdf` and `figure-3c.pdf`. Replace `3` with any number from 1 to 14. Use `--format png` for raster images or `--csv` to also save per-instance test results in `results.csv`.

For a quick test with the NYC data, run

```sh
python script/run.py --figure 7 --horizon 60 --instances 2 --train-size 2 --test-size 2 --csv
```

| Figure | Data | Horizontal axis | Curves |
| --- | --- | --- | --- |
| 1, 2 | Synthetic | γ from 0.1 to 1, or 1 to 10 | SAM by weight dispersion σ |
| 3 | Synthetic | Maximum mean sojourn time D | Online policies |
| 4 | Synthetic | Arrival rate lower bound ℓₘ | Online policies |
| 5 | Synthetic | Weight dispersion σ | Online policies |
| 6 | Synthetic | Uniform half-width Δ, mean 5 | Online policies |
| 7 | NYC | Maximum mean sojourn time D | Online policies |
| 8 | NYC | Weight factor A | Online policies |
| 9 | NYC | Number of trip types m | Online policies |
| 10, 11 | Synthetic | γ from 0.1 to 1, or 1 to 10 | COL by σ |
| 12 | Synthetic | γ from 1 to 10 | SAM by ℓₘ |
| 13 | NYC | γ from 1 to 10 | SAM by A |
| 14 | NYC | γ from 1 to 10 | SAM by m |

Panels (a), (b) and (c) use geometric, discrete uniform and Poisson sojourn times, respectively. Figure 6 uses discrete uniform times in all three panels with σ equal to 1, 3 and 5. The [experiment grid](src/fom/design.py) specifies every parameter value.

## Experiment sizes

The defaults are 500 arrivals per path, 10 instances per setting, 20 training paths and 20 test paths per instance. For the sample sizes in the paper, run

```sh
python script/run.py --figure 3 --horizon 5000 --instances 10 --train-size 10 --test-size 10 --output output/paper
```

Use `--jobs 4` to run four cases in parallel if your license permits it. The default is one worker. Runs with the same figure number and output location replace files of the same name. Use a different `--output` directory to keep runs separate.

## Reading the results

- Figures 3–9 compare GRD, BAT, RCP, SAM+ and COL+. Figures 7–9 also include HG. Each instance uses a separate training split to select the batch size, RCP parameter, sampling multipliers and HG depth. All policies share the same test paths. The γ sweeps evaluate each γ directly on common test paths and skip training.
- Each CSV row records the panel, environment, instance, algorithm, selected parameter (`tuned`) or sweep value (`gamma`), total test reward and integer offline optimum (`off`). The empirical competitive ratio (`ratio`) is total reward divided by total offline reward. The plots average these ratios across instances.
- Plotting rounds the means to three decimals and applies a five-point quadratic Savitzky–Golay filter to Figures 3–9. Use the unrounded CSV values for numerical comparisons.
- Random streams are fixed for reproducibility. Each instance draws new paths. Synthetic weights and arrival probabilities are shared at a given setting. Figure 6 also fixes the type means.
- [NYC preprocessing](src/fom/nyc.py) reads 200,000 pickup and drop-off coordinate pairs from `data/nyc_trips.npz`. It filters each stream separately and pairs the retained coordinates by position, so endpoints can come from different trips. It selects the m most frequent origin–destination pairs on a 20 × 20 grid. A shared route earns zero if it exceeds the combined solo distance.
