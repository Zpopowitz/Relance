# When each project spends its money

This note is for a School Committee member. The dollars are in `output/sequencing.json`. The script is `python sequencing/run.py`. Nothing here is a vote. A person has to sign off before a start year is used in public.

The ranking says which projects matter most. This note says which year the cash falls in, from FY27 through FY31.

## The headline

**Optimized sequencing saves $3,050,722 in escalation and delay vs the published order, at the same annual cash.**

That is not a cheaper construction bid. The bars add up to the same escalated total either way, **$655,708,035**. The saving is the cost model's cost of waiting: less time paying escalation, energy bills, BERDO payments, and emergency repairs on the projects that were moved earlier, minus the extra waiting cost on the one program that was held back.

## What "the same annual cash" means

The capital plan file does not say how much of each project falls in FY27, FY28, FY29, FY30, or FY31. Neither do the FY24, FY25, or FY26 history files. There is a total and an amount already spent. There is no year column.

So the annual limit is built from the plan's own status:

| Where the plan says the project is | First year of spending | Can it move? |
| --- | --- | --- |
| In construction | FY27 | No. The job has started. |
| In design, and the line is construction | FY28 | No. Design has started. The cost model starts construction in calendar 2028, which is FY28. |
| In design, and the line is the study itself | FY27 | No. |
| Study already underway, and the line is the study | FY27 | No. |
| Study underway, but the line is construction (Madison Park, Kennedy Academy envelope) | FY29 | Yes. |
| New project | FY29 | Yes. |
| To be scheduled | FY30 | Yes. |
| Annual program (bathrooms, roofs, cameras, the MSBA reserve, and the other district programs) | Spread across all five years | The mix can change. No program can put more than half its budget in one year. |

Adding up that published timing produces the cash limit:

| Year | Cash limit |
| --- | ---: |
| FY27 | $161,026,159 |
| FY28 | $131,733,545 |
| FY29 | $129,869,417 |
| FY30 | $144,070,689 |
| FY31 | $89,008,225 |
| Five-year total | $655,708,035 |

FY27 is the high year because White Stadium and the other jobs already in construction land there. FY31 is the low year. An even split would be **$131,141,607** a year. That shape is in the file as an alternative. The published schedule does not fit it: FY27 would be **$29.9 million** over a flat cap. Work already in construction in FY27 is **$112.1 million** by itself.

## How a project's cash is spread

The dollar in the bar is the escalated total from `output/cost_model.json`. It is spread over the length of the job. Moving the job does not change that total. The cost of moving is a separate line, the cost of delay, so escalation is not counted twice.

The shape is a planning judgment. The lengths follow the durations already used in the cost model.

| Kind of job | Years | Share of the escalated total |
| --- | --- | --- |
| Repair | 2 | 40%, then 60% |
| Renovation | 3 | 20%, 50%, 30% |
| New building not yet started | 5 | 10%, 18%, 34%, 24%, 14% |
| Study or design line | 2 | 45%, then 55% |
| Repair already in construction | 2 | 70%, then 30% |
| Renovation already in construction | 3 | 45%, 35%, 20% |
| White Stadium, already in construction | 4 | 35%, 30%, 22%, 13% |

District programs are not a single bell curve. In the published schedule each of them is 20 percent a year. The optimizer may bunch a program, up to half in one year.

Radiator covers, drinking water, cameras, elevators, and security-and-life-safety keep at least 10 percent of their budget in every year. The schedule cannot pause those to free cash.

## What the three schedules do

**Published.** Every project starts in the year in the table above. District programs are split evenly. Delay cost versus that timing is **$0**, by definition. Peak year is FY27, **$161,026,159**.

**Optimized.** Same cash limit each year. A small linear program (PuLP, CBC, seed 2026) chooses start years and program mixes to minimize the cost of delay plus a risk penalty. One thread, so the same file comes back if you run it again.

**Risk-first.** Same cash limit. Ignores the delay dollars and spends the earliest cash on the highest risk score. A higher score's dollars go before a lower score's. A small study does not jump a larger project just because one dollar is a bigger share of the small budget.

The risk penalty inside the optimized schedule is 2 percent of the capital-plan budget per year of lateness, times the risk score divided by 100. Early starts do not get a bonus from this term. Their bonus is the negative delay cost. The 2 percent is a judgment, so a high-risk line is not held back only because its dollar delay is small. It is not a bid.

## Where the $3.1 million comes from

The optimizer moves named repair programs into FY27 and FY28, and it pays for that by holding the MSBA Accelerated Repair reserve until FY30 and FY31.

Moved earlier, and what that saves against the published year:

| Project | Shift | Delay saved |
| --- | ---: | ---: |
| Roof repairs | 1.5 years earlier | $1,134,410 |
| HVAC repairs | 1.5 years earlier | $959,460 |
| Building envelope repairs | 1.5 years earlier | $954,088 |
| Schoolyards | 1.2 years earlier | $427,628 |
| Pre-K expansion | 2 years earlier, to FY27 | $387,888 |
| Kennedy Academy envelope | 2 years earlier, to FY27 | $241,632 |
| Five design studies (Blackstone, Mel King, Roxbury, Allston, West Roxbury) | 3 years earlier, to FY27 | $98,182 each |
| Elevators, and security and life safety | under half a year | $278,007 together |

Held later:

| Project | Shift | Extra delay |
| --- | ---: | ---: |
| MSBA Accelerated Repair reserve, $58.0 million escalated | 1.5 years later, all of it in FY30 and FY31 | $1,823,301 |

The saves minus the reserve's extra delay equal **$3,050,722**.

Roofs, HVAC, and envelope are small budgets on buildings that keep running up energy and BERDO bills. The reserve is large, but the state reimburses about 59 percent of it and no school is named, so waiting on the reserve costs less per dollar than waiting on a named roof. Madison Park, $125 million escalated, stays in FY29–FY31. Pulling a renovation of that size into FY27 would need a hole the other programs are not big enough to open, not without costing more than Madison's one-year delay.

Holding the whole reserve until FY30 is what these dollars say. It is not a reason to turn down an MSBA invitation. If an invitation arrives, that school becomes a pinned project and this schedule should be run again.

The reserve also carries the risk penalty: **$775,500**. That is the entire risk exposure on the optimized schedule. The delay saving is larger than that penalty, which is why the solver still holds the reserve.

Risk-first spends the earliest cash on the highest risk score and does not look at the delay dollars. On the current scores it does pull roofs, bathrooms, and envelope work forward. It also pulls the MSBA reserve forward. It pays for that by delaying HVAC, capital maintenance, cameras, technology, and pools. HVAC is an expensive program to delay, and on these weights it is not one of the highest scores. The net is **$933,943 more** delay than the published timing. Following the risk rank, and not the delay dollars, gives the saving back.

## A 10 percent cut

The cut keeps every project that is already in design or construction. The reduction comes out of district programs and projects that have not started. The five-year total falls from **$655,708,035** to **$590,137,232**. Cash that no longer fits can slip into FY32–FY34, which are outside this appropriation. About **$65.6 million** does.

Against the optimized schedule, the cut adds **$4,346,580** of delay. Almost all of that is one project:

| What slips | What it costs on top of the optimized schedule |
| --- | ---: |
| Madison Park, from FY29 to FY30. The last year of the renovation falls in FY32. | $3,049,550 |
| The MSBA reserve, further than it already moved | $735,412 |
| Schoolyards, security and life safety, and elevators, part of the way back | $561,618 |

Madison Park is the project a cut hits. It is not pinned, it is the largest movable line, and a one-year slip is about $3.0 million on the cost model's one-year figure.

## An even $131 million a year

The file also solves the flat cap, under `alternatives.even_split`. The published timing does not fit: FY27 is over by **$29.9 million**. The best delay schedule that does fit the flat cap costs **$3,854,203 more** in delay than the published timing. Flattening the cash means pushing flexible work out of the year White Stadium and the other construction jobs already fill.

## How to read a delay dollar

For a whole project, the 1-year, 3-year, and 5-year figures come from `output/cost_model.json`. The years in between are a straight line. Starting a year early is counted as a saving equal to the one-year figure. For a district program, the delay is the one-year figure times how far the dollar-weighted middle of the program moves from FY29.

Some of those delay dollars are simulated emergency-repair work orders. The cost model marks those slices. Escalation, energy, and BERDO in the same total are not simulated. This schedule does not split the saving back into those four slices.

Net city cost each year is that year's escalated spend times the project's net-to-escalated ratio. On the optimized schedule the city's share is about $142.7 million in FY27, $122.4 million in FY28, $113.9 million in FY29, $88.3 million in FY30, and $48.7 million in FY31. The MSBA share is spread with the spending. In practice the grant arrives on MSBA's calendar, not with each invoice.

About **$44.6 million** is already expended. It is still inside the bars, because the cost model does not subtract it. A cash request should take expended off the top.

The model constrains cash. It does not constrain how many design studies the staff and the designer pool can run at once. Five studies move to FY27 because they are small in dollars. Someone still has to staff them.

## What this does not decide

- It does not change a bid, a grant, or an MSBA vote.
- It does not know a bid date. The October 2026 MSBA estimated-bid-date PDF has no text this script can read, so nothing is pinned from a bid year. Being on the MSBA list, by itself, does not pin a project.
- It does not treat simulated repair tickets as city invoices.

Rebuild with `python sequencing/run.py`. A different annual cash limit is a JSON object with FY27 through FY31, passed as `--limits`.
