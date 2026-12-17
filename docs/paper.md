# IEEE Access manuscript

Copy the LaTeX block into a .tex file and compile it with the [IEEE Access template](https://ieeeaccess.ieee.org/authors/preparing-your-article/). Compile from the repository root or the docs directory to include the existing result figures.

```latex
\documentclass{ieeeaccess}
\usepackage{cite}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{url}

% Some IEEE Access classes request regular PostScript fonts as series n.
\begingroup
  \usefont{T1}{ptm}{m}{n}
  \usefont{T1}{phv}{m}{n}
  \usefont{T1}{pcr}{m}{n}
\endgroup
\DeclareFontShape{T1}{ptm}{n}{n}{<->ssub * ptm/m/n}{}
\DeclareFontShape{T1}{ptm}{n}{it}{<->ssub * ptm/m/it}{}
\DeclareFontShape{T1}{phv}{n}{n}{<->ssub * phv/m/n}{}
\DeclareFontShape{T1}{pcr}{n}{n}{<->ssub * pcr/m/n}{}

% The bundled Formata family supplies italic for the slanted running header.
\IfFileExists{t1formata.fd}{%
  \begingroup\usefont{T1}{formata}{m}{it}\endgroup
  \DeclareFontShape{T1}{formata}{m}{sl}{<-> t1-formata-mediumitalic}{}%
}{}

\graphicspath{{reports/}{../reports/}}
\newcommand{\resultfigure}[3]{%
  \begin{figure}[!t]
  \centering
  \IfFileExists{reports/#1}{\includegraphics[width=\columnwidth]{#1}}{%
    \IfFileExists{../reports/#1}{\includegraphics[width=\columnwidth]{#1}}{%
      \fbox{\parbox{0.87\columnwidth}{\centering Repository figure\\
      \path{#1}}}}}%
  % Older IEEE Access classes read this width when formatting figure captions.
  \def\xfigwd{\columnwidth}%
  \caption{#2}\label{#3}
  \end{figure}%
}

\begin{document}

% Supply affiliations, corresponding-author contact details, and five verified
% biographies before submission. Add funding information if applicable.
% Publication history and article DOI are supplied by the publisher.
\doi{Pending assignment}
\vol{XX}\year{XXXX}
\title{Energy-Aware Task Allocation and Replanning for Heterogeneous Unmanned Aircraft in Urban Disaster Response}
\author{\uppercase{Nithin Gowda R S}, \uppercase{Srikrishna G S},
\uppercase{Dhanush M},\\
\uppercase{Sudhanva Kalgundi}, and
\uppercase{Dr Karanam Sunil Kumar}}
\markboth{Gowda \headeretal: Energy-Aware Task Allocation for Urban Disaster Response}
{Gowda \headeretal: Energy-Aware Task Allocation for Urban Disaster Response}

\begin{abstract}
Urban disaster response requires aircraft to survey affected districts, search for survivors, deliver supplies, and maintain communications while airspace and charging availability change. This study presents a simulation framework for heterogeneous unmanned aircraft that couples task assignment with route cost, battery reserve, and shared charging capacity. The framework supports centralized, decentralized, and hybrid coordination and replans in response to mission disruptions. Evaluation comprises 2,700 simulated missions and 80 allocations across 20 small benchmark instances. In a paired comparison with travel-time-first assignment and reactive charging, joint planning increased mean priority-weighted completion from 39.5\% to 61.1\%, a relative gain of 54.7\% with a 95\% confidence interval of 45.3\% to 64.0\%. The corresponding 1.3\% reduction in energy per completed task fell short of the 15\% study target. With partial charging and battery swapping enabled, queue-aware scheduling reduced mean station wait from 2.17 to 0.47 minutes. Under the largest modeled blackout and highest packet-loss floor, decentralized and hybrid coordination yielded modest completion gains over centralized coordination. The default configuration recorded no battery depletion across 30 missions, while other treatments recorded depletions following emergency-landing commands. These findings quantify trade-offs among completion, critical-task response, charging congestion, and planning latency.
\end{abstract}

\begin{keywords}
Disaster response, energy-aware planning, multi-robot task allocation, replanning, unmanned aerial vehicles.
\end{keywords}

\titlepgskip=-15pt
\maketitle

\section{Introduction}
\PARstart{U}{nmanned} aerial vehicles (UAVs) can support damage assessment and search where ground access is limited. Deployments such as the Hurricane Ian response illustrate the diversity of aircraft and tasks involved \cite{manzini}. In an urban earthquake scenario, a thermal search aircraft, a medical delivery aircraft, and an airborne relay can all compete for the same charging infrastructure. The shortest flight to a job can lead to an infeasible loaded leg or leave insufficient energy for a return. After dispatch, an outage or change in airspace can invalidate a previously feasible route.

We study rolling allocation in a synthetic city with mixed aircraft capabilities, time windows, hazardous regions, and intermittent connectivity. We ask how accounting for charging during assignment affects service, how allocation continues across communication partitions, and how changing workload and disruption affect mission performance. The software and archived experiments accompany the study \cite{repository}.

\begin{enumerate}
\item The simulator connects three-dimensional routing, payload-sensitive energy estimates, shared station scheduling, and event-triggered replanning.
\item A common mission engine supports centralized, peer-to-peer, and hybrid coordination. Hybrid coordination can allocate work within isolated groups and reconcile duplicate claims upon reconnection.
\item Seven studies quantify trade-offs in mission completion, response, energy, and planning time and document incidents and small-instance solver outcomes.
\end{enumerate}

\section{Related Work}
Gerkey and Matari\'c frame multi-robot task allocation in terms of robot capacity, task requirements, and time horizon \cite{gerkey}. Our aircraft can perform sequences of jobs whose timing and energy requirements affect subsequent assignments. The consensus-based bundle algorithm (CBBA) of Choi \emph{et al.} combines local bundle construction with agreement on winning bids \cite{choi}. We use that structure for peer allocation and extend the exchange to provisional station use. Dynamic reservations and charge insertion can change marginal bids and therefore affect the assumptions on which consensus guarantees depend.

The routing layer draws on A* \cite{hart}, Lazy Theta* for three-dimensional any-angle search \cite{nash}, and D* Lite for incremental route repair \cite{koenig}. The rotary-wing model follows the propulsion decomposition of Zeng \emph{et al.} \cite{zeng}. The route improver draws on the adaptive large neighborhood search framework of Ropke and Pisinger \cite{ropke}. This study evaluates the interaction of these methods in closed-loop missions with changing tasks and shared energy infrastructure.

\section{Mission Model}
\subsection{Airspace, Tasks, and Resources}
The baseline mission lasts 5,400~s with a 1~s simulation step. The procedural city spans $10\times10$~km, with a 25~m horizontal resolution and flight altitude bands at 30, 60, 90, 120, and 150~m. Buildings, airspace restrictions, evolving fire and flood regions, wind, and localized radio blackouts affect movement or connectivity. Tasks include district survey, search and rescue (SAR), confirmation, medical pickup and delivery, and relay work. A task carries a location or footprint, release time, priority from 1 to 5, service requirements, and applicable time windows or deadlines. Pickup precedes delivery on the same aircraft, and payload changes affect subsequent travel costs.

\begin{table}[!t]
\caption{Default Fleet Parameters}
\label{tab:fleet}
\centering
\small
\setlength{\tabcolsep}{3pt}
\begin{tabular}{lrrrr}
\hline
Class & Count & Cruise (m/s) & Pack (Wh) & Load (kg)\\
\hline
Scout & 6 & 15 & 250 & 0.5\\
Heavy & 3 & 12 & 1000 & 8.0\\
Fixed-wing VTOL & 2 & 22 & 800 & 1.0\\
Relay & 2 & 12 & 500 & 1.0\\
\hline
\end{tabular}
\end{table}

Table~\ref{tab:fleet} summarizes the default fleet and payload limits. Vertical takeoff and landing (VTOL) aircraft combine rotor-powered vertical flight with wing-borne transit. The two bases provide four and three slots, respectively, and two field stations provide two slots each. The bases are rated at 600~W and the field stations at 400~W. One base and one field station support pack swaps. The default script introduces a fire plume at 10~min, critical confirmations at 15~min, medical deliveries and a corridor restriction at 20~min, a station outage at 30~min, a motor fault at 35~min, flood expansion and mobile station relocation at 40~min, and a blackout from 45 to 60~min.

\subsection{Simulation Loop}
Each tick applies scheduled and seeded stochastic events, registers visible tasks, updates the stations and airspace, recomputes communication groups, and evaluates reserve, collision, and route-start conditions. Relay and allocation decisions precede flight and station advancement. The engine then records telemetry and simulated sensor observations. The aircraft finite-state controller covers transit, task execution, charging, return, and failure. The task ledger tracks ownership, first start, progress, completion, expiry, and cancellation. The same engine powers the interactive console and batch experiments.

\section{Routing, Energy, and Allocation}
\subsection{Routing and Cost Estimation}
The transit layer offers three-dimensional A*, Lazy Theta*, and D* Lite. The default Lazy Theta* router considers line-of-sight shortcuts through traversable voxels. Smoothing checks candidate segments against occupancy. For survey and SAR, the planner constructs parallel passes using the sensor footprint, requested polygon, and traversable airspace. Defaults include a 50~m hazard buffer and 15~m planning separation. Execution applies route-aware avoidance and tracks collision events using a separate 5~m distance threshold.

The cost oracle provides a fast estimate for ranking candidates and a routed estimate for rebuilding selected plans. The fast estimate uses a calibrated horizontal detour factor and separate vertical contributions. The routed estimate evaluates an explicit waypoint path with time- and payload-dependent costs. Grid changes invalidate cached paths. The execution layer rechecks active routes and the next step as airspace changes. Keeping inexpensive estimates in the inner allocation loop reduces routing calls, while the rebuild and step checks expose discrepancies between estimated and flyable plans.

\subsection{Energy and Station Feasibility}
For rotary-wing flight at airspeed $v$, the propulsion model is
\begin{align}
P_{\mathrm{rot}}(v)
={}&P_0\left(1+\frac{3v^2}{U_{\mathrm{tip}}^2}\right)
 +P_i\left(\sqrt{1+x^2}+x\right)^{-1/2}\nonumber\\
&+\tfrac{1}{2}d_0\rho sAv^3,\\
x={}&\frac{v^2}{2v_0^2},\qquad v_0=\sqrt{\frac{mg}{2\rho A}}.
\end{align}
Here $P_0$ and $P_i$ are hover profile and induced power, $U_{\mathrm{tip}}$ is rotor tip speed, $d_0$ is the fuselage drag ratio, $\rho$ is air density, $s$ is rotor solidity, and $A$ is combined rotor disc area. Mass $m$ includes payload and $g$ is gravitational acceleration. Electrical draw includes drivetrain losses, positive climb work, and avionics and sensor power. Wing-borne thrust power is
\begin{equation}
P_{\mathrm{wing}}(v)=\tfrac{1}{2}\rho v^3 S C_{D0}
   +\frac{2(mg)^2}{\rho v S\pi e A_R},
\end{equation}
with wing area $S$, parasite drag coefficient $C_{D0}$, Oswald efficiency $e$, and aspect ratio $A_R$. The model uses lift rotors in hover and below 1.3 times the payload-dependent stall speed. Wind affects ground speed and hence leg time. With time in seconds and power in watts, energy drawn from the pack is
\begin{equation}
E_{\mathrm{Wh}}=\frac{1}{3600}\int
  \frac{P_{\mathrm{bus}}(t)}{\eta_{\mathrm{dis}}(P_{\mathrm{bus}}(t))}\,dt,
\end{equation}
where the discharge efficiency $\eta_{\mathrm{dis}}$ can decrease with power draw. Charging uses a two-rate approximation, at rated power up to 80\% of nominal capacity and half power above that threshold.

Let $B$ denote energy remaining, $C$ nominal capacity, and $B_{\mathrm{floor}}$ the lower bound associated with the usable fraction. Dynamic reserve requires
\begin{equation}
 B \ge B_{\mathrm{floor}}+\kappa E_{\mathrm{home}}+\mu C ,
 \label{eq:reserve}
\end{equation}
where $E_{\mathrm{home}}$ is the lowest estimated return energy among reachable, usable stations. Defaults are 90\% usable capacity, $\kappa=1.3$, and $\mu=0.05$. The route evaluator checks reserve at travel and service boundaries, enforces payload limits and hard deadlines, and checks a terminal return. It advances time and energy during travel, service, loiter, charging, and swapping.

Station scheduling tracks finite service slots and pack inventory. A used swap pack requires recharging before it becomes available again. The scheduler forecasts feasible service intervals and the station runtime handles actual arrivals, service interruptions, and outages. Reactive charging uses a threshold and retains dispatch reserve checks. Predictive insertion can add charging during route construction and evaluates it using a planning view without existing reservations. Queue-aware scheduling consults existing bookings and can test partial charging when a full stop would queue. Arrival times can deviate from the forecast as plans change or flights are delayed.

\subsection{Objective and Allocation Methods}
Let $\mathcal{S}$ and $\mathcal{U}$ denote assigned and unassigned candidate tasks in a planning round. For task $j$, let $p_j$ be its priority, $a_j$ the later of release and window opening, $s_j$ its planned start, $f_j$ its planned finish, and $d_j$ its soft deadline. Reward weight is $w_j=b^{p_j-1}$, and discount rate is $\lambda_j=(\ln 2)w_j/(hb^4)$. With $[z]_+=\max(0,z)$, the common score has the form
\begin{align}
J={}&\sum_{j\in\mathcal{S}} w_j e^{-\lambda_j[s_j-a_j]_+}
-\alpha E-\beta Q-\sigma M\nonumber\\
&-\gamma\left(\sum_{j\in\mathcal{S}}w_j[f_j-d_j]_+
+\sum_{j\in\mathcal{U}}w_j[H-d_j]_+\right).
\label{eq:objective}
\end{align}
Here $E$ is scored energy in watt-hours, $Q$ is forecast station queue time in seconds, $M$ is the count of penalized owner changes, and $H$ is the evaluation horizon. Defaults are $b=2$, $h=1800$~s, a horizon 3600~s ahead of the current planning time, and $(\alpha,\beta,\gamma,\sigma)=(0.001,0.01,0.005,0.5)$. Feasibility checks apply before dispatch.

GreedyNearest selects nearby feasible work. HungarianRolling solves a one-task-per-aircraft matching per round. SequentialAuction selects by additional route-finish time. Energy-aware insertion evaluates candidate positions in existing routes and can insert charging stops. Regret-$k$ ordering favors tasks whose alternatives lose more value relative to the best placement. Prefix reuse limits evaluation to the affected suffix. Adaptive large neighborhood search (ALNS) starts from insertion and applies destroy-and-repair moves within a time and iteration budget. The small-instance reference uses the OR-Tools constraint programming solver CP-SAT on a discretized model of routing, time, battery, and station constraints. Exact waypoint reconstruction and plan validation provide a separate check on reference and heuristic assignments.

\section{Coordination and Replanning}
\subsection{Operating Across Network Partitions}
The communication graph models links among aircraft and the ground control station (GCS) using a log-distance model and scheduled blackout regions. A peer message bus models delivery latency and packet drops and counts traffic and consensus rounds. In centralized mode, the selected allocator serves the GCS-reachable group. In decentralized mode, bundle allocation runs within connected groups. Hybrid mode uses a central allocator in the GCS component and energy-aware CBBA in isolated components. Task partitioning in hybrid mode limits competition between isolated groups. Centralized aircraft can initiate a lost-link return after the configured 30~s timeout.

Peer agents construct bundles using marginal gains, exchange winner and bid information, and release the affected suffix after losing a task. Energy-aware CBBA can warp bids to constrain increases within a bundle and exchange provisional station bookings. Capacity conflicts can invalidate a bundle suffix and require reconsideration. Message loss and a finite round budget can leave conflicts to be resolved when the plan is constructed and validated. On reconnection, the engine reconciles duplicate task claims and protects work such as an in-progress delivery with payload on board.

An optional relay planner proposes timed relay jobs for predicted connectivity gaps. These jobs consume service time and energy. The ledger tracks implicit relays separately, so completion of these automatically generated jobs does not inflate the mission-task score.

\subsection{Replan Triggers and Execution}
The replanning manager combines periodic batching with signals from task arrivals, failures, station outages, hazard changes, and deviations in state of charge. Eligible busy aircraft may be reconsidered when urgent work or a degraded plan warrants reassignment. A minimum dwell time constrains ordinary preemption, and the objective penalizes owner changes. The baseline uses a 30~s batching interval, a 20~s minimum dwell, a 10\% state-of-charge deviation threshold, and a nominal 2~s replanning budget setting. The replanning manager does not enforce this setting as a wall-clock cutoff, so the experiments measure observed latency. Execution-level responses include return, hazard escape, near-term route repair, and collision avoidance.

\subsection{Operator Interface and Evidence}
The simulator records configuration, events, telemetry, and plans. The FastAPI service provides state, world geometry, hazards, controls, and replay data. The React client applies streamed deltas and displays routes, tasks, stations, battery reserves, and stale connection status. Operators can create, reprioritize, or cancel tasks and ground or release aircraft. Replay allows time scrubbing and event jumps. Analysts can inspect aircraft, queues, and task ownership around a failure or outage. The simulation studies did not measure operator performance.

\section{Evaluation Protocol}
\subsection{Study Design}
Table~\ref{tab:studies} summarizes the experimental matrix. E1--E6 use 30 seeds per treatment, paired within a study through named random streams. E7 uses 20 small instances, each with five aircraft and 8--12 tasks in a $3\times3$~km city. The archived reports contain treatment settings, per-run outcomes, and figures.

\begin{table*}[!t]
\caption{Experiment Design and Number of Evaluations}
\label{tab:studies}
\centering
\begin{tabular}{lp{0.57\textwidth}r}
\hline
Study & Treatment factors & Evaluations\\
\hline
E1 Allocation & Five allocators with common coordination and queue-aware charging & 150 missions\\
E2 Energy policy & Three policies crossed with partial charging and swap stock enabled or disabled & 360 missions\\
E3 Joint planning & Joint insertion and queue-aware charging compared with travel-time-first assignment and reactive charging & 60 missions\\
E4 Communications & Four coordination/relay variants crossed with four blackout extents and three packet-loss floors & 1440 missions\\
E5 Scalability & Four fleet sizes crossed with four initial assessment workloads & 480 missions\\
E6 Dynamic events & Default and six single-factor changes to failures, arrivals, or outages & 210 missions\\
E7 Solver reference & CP-SAT, insertion, insertion with ALNS, and CBBA on 20 instances & 80 allocations\\
\hline
\end{tabular}
\end{table*}

E3 holds centralized coordination and dispatch safeguards fixed. The decoupled treatment assigns by travel time before screening routes and energy, deferring candidates that fail screening. The contrast consequently combines the ordering of allocation decisions with the charging policy. E4 uses east-side blackout strips covering 0\%, 25\%, 50\%, or 75\% of the world and loss floors of 0.02, 0.10, and 0.30. E5 uses 5, 13, 25, or 40 aircraft and workloads of 20, 60, 120, or 200 assessment tasks, all released at time zero. E6 varies the mean time between aircraft failures over 20,000, 10,000, and 5,000~s, random arrival rates over 0.5, 1, and 2 per minute, and scripted outages over zero, one, and three.

\subsection{Metrics and Statistical Analysis}
Let $\mathcal{T}$ contain released noncancelled mission tasks, excluding implicit relays, and let $\mathcal{C}\subseteq\mathcal{T}$ be completed tasks. Priority-weighted completion (PWC) is
\begin{equation}
 \mathrm{PWC}=\frac{\sum_{j\in\mathcal{C}}p_j}{\sum_{j\in\mathcal{T}}p_j}.
 \label{eq:pwc}
\end{equation}
Deadline satisfaction divides the number of tasks completed by their soft deadline by $|\mathcal{T}|$. Critical response averages release-to-first-start times among started priority-5 tasks. Start counts help interpret this mean because tasks that never start contribute no latency observation. Energy per task divides fleet energy expended by completed tasks. Station wait measures arrival-to-service delay. Productive utilization divides productive flight time by total airborne time. Connectivity averages, across aircraft, the fraction of live ticks with GCS reachability. Coverage aggregates achieved progress weighted by task area and planned coverage. Planning latency is elapsed computation time, distinct from simulation time and modeled message latency.

The archived analysis uses seeded percentile bootstrap 95\% confidence intervals with 10,000 resamples. Reported paired differences and ratios of means use paired resampling. Paired Wilcoxon signed-rank tests, rank-biserial effect sizes, and Holm adjustment are reported for the comparison families defined in each study. Means are taken over finite run-level observations.

\section{Results}
\subsection{E1 and E2: Allocation and Charging}
\begin{table}[!t]
\caption{E1 Means Across 30 Missions per Allocator}
\label{tab:e1}
\centering
\small
\setlength{\tabcolsep}{3pt}
\begin{tabular}{lrrr}
\hline
Allocator & PWC (\%) & Wh/task & Response (min)\\
\hline
GreedyNearest & 64.8 & 162.95 & 9.71\\
HungarianRolling & 63.6 & 197.09 & 5.83\\
SequentialAuction & 64.8 & 148.84 & 11.43\\
Insertion + ALNS & 62.8 & 177.18 & 5.63\\
Energy-aware CBBA & 62.6 & 175.69 & 5.37\\
\hline
\end{tabular}
\end{table}

SequentialAuction had the lowest mean energy per completion and tied GreedyNearest for the highest rounded mean PWC (Table~\ref{tab:e1}). Insertion with ALNS reduced mean critical response by 4.08~min compared with GreedyNearest and used 8.7\% more energy per completed task. Energy-aware CBBA had the shortest mean critical response in this comparison. The rankings varied with the success metric.

With partial charging and swapping enabled in both E2 arms, mean wait fell from 2.17 to 0.47~min under queue-aware scheduling. The paired relative reduction of 78.4\% (95\% confidence interval, 67.4\%--86.0\%) exceeded the 30\% target. Mean visits rose from 25.9 to 30.8. PWC changed from 61.2\% to 61.1\%, and productive airborne utilization from 47.3\% to 44.8\%. The shorter waits accompanied more station visits and similar completion.

\subsection{E3: Joint Versus Decoupled Planning}
Mean PWC increased from 39.5\% to 61.1\% (Fig.~\ref{fig:joint}), or 54.7\% relative to the decoupled mean (paired 95\% confidence interval, 45.3\%--64.0\%). Twenty-nine of 30 paired missions improved. Mean completions increased from 33.3 to 48.0, and priority-5 starts from 4.5 to 9.8 per mission. Mean critical response decreased from 21.13 to 5.79~min. The relative PWC gain exceeded the 10\% study target.

Energy per completed task fell from 187.82 to 185.29~Wh. The ratio of means was 0.987 (paired 95\% confidence interval, 0.936--1.041). The estimated saving fell short of the 15\% target. The mean per-mission maximum GCS planning time rose from 0.61 to 4.76~s.

\resultfigure{joint_vs_decoupled/figures/kpi_pwc.pdf}
{Priority-weighted completion in the joint and decoupled planning treatments (E3).}
{fig:joint}

\subsection{E4: Blackouts and Packet Loss}
At 75\% blackout extent and a loss floor of 0.30 (Fig.~\ref{fig:blackout}), centralized, decentralized, hybrid, and hybrid with implicit relay planning achieved mean PWC of 58.6\%, 60.8\%, 60.5\%, and 60.3\%, respectively. Connectivity ranged from 87.4\% to 87.5\% across these arms. Decentralized mean critical response was 5.30~min versus 5.77~min for centralized operation. At that blackout extent, raising the loss floor from 0.02 to 0.30 increased the decentralized mean from 22.70 to 35.14 rounds per negotiation. Mean decentralized messages per mission increased from 226,813 to 350,718, and the mean of per-mission maximum planning times was 6.29~s at the severe setting. Enabling implicit relay planning in hybrid mode changed PWC by $-0.15$ percentage points (paired 95\% interval, $-0.89$ to $+0.62$). The relay-enabled arm completed 11 of the 20 implicit jobs generated in that setting.

\resultfigure{comm_degradation_sweep/figures/blackout_pwc_loss-0.3.pdf}
{Priority-weighted completion by blackout area and coordination treatment at a packet-loss floor of 0.30 (E4).}
{fig:blackout}

\subsection{E5 and E6: Scaling and Disruption}
\begin{table}[!t]
\caption{E5 Results at 200 Initial Assessment Tasks}
\label{tab:scale}
\centering
\small
\setlength{\tabcolsep}{3pt}
\begin{tabular}{rrrrr}
\hline
UAVs & PWC (\%) & p95 (s) & Max. (s) & RSS (MiB)\\
\hline
5  & 51.4 & 0.72 & 1.64 & 691\\
13 & 86.5 & 0.46 & 3.73 & 744\\
25 & 98.8 & 0.40 & 6.92 & 763\\
40 & 99.4 & 0.26 & 10.50 & 776\\
\hline
\end{tabular}
\par\smallskip\footnotesize The 95th percentile (p95), maximum, and peak resident set size (RSS) are means of per-run summaries.
\end{table}

Figure~\ref{fig:scale} compares the four fleet sizes at each initial workload. In E5, the 40-aircraft fleet completed nearly all weighted assessment work at 200 tasks (Table~\ref{tab:scale}). The longest individual planning cycle in that arm took 13.24~s and peak observed process RSS reached 815~MiB. Mean planning p95 fell as fleet size increased at this workload, while mean per-run maxima rose. This divergence illustrates the importance of reporting the most expensive rounds alongside typical latency. Process RSS includes setup, planning, recording, and serialization. Twelve collisions were recorded across E5, of which ten were in 40-aircraft missions.

\resultfigure{scalability/figures/scalability_pwc.pdf}
{Priority-weighted completion across fleet sizes and seeded assessment workloads (E5).}
{fig:scale}

\begin{table}[!t]
\caption{E6 Contrasts Against the Default Mean PWC of 62.3\%}
\label{tab:robustness}
\centering
\small
\setlength{\tabcolsep}{3pt}
\begin{tabular}{lrrr}
\hline
Perturbation & PWC (\%) & Change (pp) & Paired 95\% CI\\
\hline
Failure MTBF 10000 s & 58.3 & $-4.0$ & $[-6.2,-1.8]$\\
Failure MTBF 5000 s & 50.5 & $-11.8$ & $[-14.5,-9.2]$\\
1 arrival/min & 51.9 & $-10.5$ & $[-12.5,-8.5]$\\
2 arrivals/min & 38.6 & $-23.7$ & $[-25.9,-21.4]$\\
No scripted outages & 62.5 & $+0.1$ & $[-1.5,+1.7]$\\
3 scripted outages & 59.8 & $-2.6$ & $[-4.5,-0.8]$\\
\hline
\end{tabular}
\par\smallskip\footnotesize MTBF is mean time between failures. Changes are in percentage points (pp).
\end{table}

E6 showed the largest decline in PWC at two random arrivals per minute. At that rate mean per-run planning p95 rose from 1.66 to 4.31~s. Shorter mean time between failures also reduced completion (Table~\ref{tab:robustness}). The arrival-rate contrast changes the amount of released work in the PWC denominator. Its magnitude describes the fraction of weighted demand served under increased workload.

\subsection{E7: Solver Incumbents}
\begin{table}[!t]
\caption{E7 Planned Score Gaps Against the CP-SAT Incumbent}
\label{tab:gap}
\centering
\small
\setlength{\tabcolsep}{3pt}
\begin{tabular}{lrrr}
\hline
Method & Gap (\%) [95\% CI] & Assigned & Mean s\\
\hline
CP-SAT & Reference & 184/191 & 56.89\\
Insertion & $-0.12$ [$-0.36$, $0.15$] & 185/191 & 0.21\\
Insertion + ALNS & $-0.16$ [$-0.39$, $0.11$] & 186/191 & 0.28\\
CBBA & $11.86$ [$0.10$, $27.36$] & 183/191 & 0.21\\
\hline
\end{tabular}
\end{table}

CP-SAT proved optimality for its discretized model in three instances and returned feasible incumbents with open bounds in 17. Its mean gap to its own model bound was 14.14\%. Given incumbent score $J_{\mathrm{ref}}$, the reported shared-evaluator gap is $100(J_{\mathrm{ref}}-J)/|J_{\mathrm{ref}}|$. A negative gap means the heuristic scored higher under the shared evaluator. The three Holm-adjusted planned-objective tests had $p>0.05$. Rebuilding exact waypoint paths changed the scores further. Table~\ref{tab:gap} characterizes incumbent-relative performance and leaves the optimum of the continuous mission model open.

\subsection{Default Targets and Incidents}
The E6 default arm averaged 62.3\% PWC against a 90\% target, 47.4\% deadline satisfaction against an 85\% target, and 5.70~min critical response against a 4~min target. There were 293 starts among 389 released priority-5 tasks. Productive fleet utilization was 45.6\%, survey coverage was 81.6\%, and connectivity was 99.2\%. The worst centralized planning cycle took 6.16~s against a 2~s target. The default arm logged 43 reserve events and zero battery depletions.

Across E1--E6, the full data contain 26 depletions, 2985 reserve events, 18 collisions, and two invalid plans. All recorded depletions followed emergency-landing commands. In a documented run, a commanded landing route consumed more energy than remained after the aircraft lost its plan. The invalid plans involved projected capacity conflicts at station S1. These events identify cases for testing emergency-route energy and station booking consistency under disruption.

\section{Discussion and Limitations}
The queue-wait improvement in E2 and completion gain in E3 reflect different decisions. A station forecast can shift when aircraft visit and reduce time waiting for power. Integrating feasibility into task assignment can improve service by considering alternatives before dispatch. E3 changes both allocation and charging policy, so its result applies to the combination. E1 also shows that earlier critical service can accompany a higher energy cost per completion or lower overall weighted completion.

The results apply to the synthetic city, scripted events, and parameter ranges evaluated. Propulsion and charging estimates, sensor detections, and radio conditions require calibration against field measurements. The VTOL model omits explicit transition energy. A time-stepped simulation and route separation checks provide limited evidence about continuous-time flight safety. Computation measurements depend on hardware and concurrent load. A wall-clock ALNS budget can change the amount of search completed under contention. Additional city layouts, mission mixes, and field trials would test how these outcomes transfer. Operator effectiveness and interface usability require a separate evaluation.

\section{Reproducibility}
\path{configs/experiments/} contains the experiment specifications. Run-level CSVs, metadata, report summaries, and plots are under \path{reports/} \cite{repository}. The default configuration and earthquake script are in the \path{configs/} and \path{scenarios/} directories, respectively. From the repository root, install the Python environment with \verb|uv sync --locked|. To run a recorded mission and a one-seed E1 diagnostic, use
\begingroup\footnotesize
\begin{verbatim}
uv run uavsim run --seed 1 --validate-plans
uv run uavsim experiment \
  configs/experiments/allocation_comparison.yaml \
  --seeds 1 --workers 1 --out-dir runs/paper-e1
\end{verbatim}
\endgroup
Omitting the seed limit uses the configured study seed set. The test suite covers route geometry, energy and station capacity, coordination, replanning, and a seeded mission regression.

\section{Conclusion}
In simulated urban disaster response, the joint planning pipeline substantially improved priority-weighted completion over travel-time-first assignment with reactive charging. Queue-aware scheduling reduced station waiting under matched feature settings. The energy saving fell short of the study target, and peak planning latency increased with joint planning and with larger fleets. Decentralized and hybrid modes modestly improved completion at the most severe communication setting. The recorded emergency-landing depletions, station conflicts, and collisions motivate further verification before field use.

\begin{thebibliography}{00}
\bibitem{manzini}
T. Manzini, R. Murphy, and D. Merrick, \emph{Quantitative Data Analysis: CRASAR Small Unmanned Aerial Systems at Hurricane Ian}, arXiv:2308.14577, 2023. [Online]. Available: \url{https://arxiv.org/abs/2308.14577}
\bibitem{repository}
N. Gowda R S \emph{et al.}, \emph{Collaborative UAVs for Disaster Response}, software and experiment artifacts. [Online]. Available: \url{https://github.com/nithingawd/uav-disaster-collab}
\bibitem{gerkey}
B. P. Gerkey and M. J. Matari\'c, ``A formal analysis and taxonomy of task allocation in multi-robot systems,'' \emph{Int. J. Robot. Res.}, vol. 23, no. 9, pp. 939--954, 2004, doi: 10.1177/0278364904045564.
\bibitem{choi}
H.-L. Choi, L. Brunet, and J. P. How, ``Consensus-based decentralized auctions for robust task allocation,'' \emph{IEEE Trans. Robot.}, vol. 25, no. 4, pp. 912--926, 2009, doi: 10.1109/TRO.2009.2022423.
\bibitem{hart}
P. E. Hart, N. J. Nilsson, and B. Raphael, ``A formal basis for the heuristic determination of minimum cost paths,'' \emph{IEEE Trans. Syst. Sci. Cybern.}, vol. 4, no. 2, pp. 100--107, 1968, doi: 10.1109/TSSC.1968.300136.
\bibitem{nash}
A. Nash, S. Koenig, and C. Tovey, ``Lazy Theta*: Any-angle path planning and path length analysis in 3D,'' in \emph{Proc. AAAI Conf. Artif. Intell.}, 2010, pp. 147--154, doi: 10.1609/aaai.v24i1.7566.
\bibitem{koenig}
S. Koenig and M. Likhachev, ``D* Lite,'' in \emph{Proc. AAAI Conf. Artif. Intell.}, 2002, pp. 476--483.
\bibitem{zeng}
Y. Zeng, J. Xu, and R. Zhang, ``Energy minimization for wireless communication with rotary-wing UAV,'' \emph{IEEE Trans. Wireless Commun.}, vol. 18, no. 4, pp. 2329--2345, 2019, doi: 10.1109/TWC.2019.2902559.
\bibitem{ropke}
S. Ropke and D. Pisinger, ``An adaptive large neighborhood search heuristic for the pickup and delivery problem with time windows,'' \emph{Transp. Sci.}, vol. 40, no. 4, pp. 455--472, 2006, doi: 10.1287/trsc.1050.0135.
\end{thebibliography}

% Insert the five verified author biographies here.
\EOD
\end{document}
```
