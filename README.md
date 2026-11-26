# matrxasen

**`matrxasen`** (*Matrix × Eisenhower*) is a zero-dependency Python GUI tool that converts **Notion Timeline / Gantt CSV exports** into an interactive **ASCII Eisenhower Matrix**, displaying every active task as a clickable **8-digit HEX ID**.

Designed to bridge time-based planning (Gantt) and priority-based execution (Eisenhower), `matrxasen` ships with **Dark Mode**, automatic active/expired task triage (`undone.csv` & `deprecated.csv`), and one-click deadline renewal.

---

## Visual Overview

```text
                               critical                                                
                                  ▲                                                    
                                  │            ┌──────────┐                            
                                  │            │ A1B2C3D4 │                            
               ┌──────────┐       │            └──────────┘     ┌──────────┐           
               │ 9F0E1D2C │       │                             │ 7C8D9E0F │           
               └──────────┘       │                             └──────────┘           
 non-urgent ──────────────────────┼─────────────────────────────────────────► urgent   
                                  │                                                    
                                  │                    ┌──────────┐                    
               ┌──────────┐       │                    │ 4B5C6D7E │                    
               │ 3A2B1C0D │       │                    └──────────┘                    
               └──────────┘       │                                                    
                             non-critical                                              
```

- **Left / Main Canvas**: Interactive ASCII Eisenhower Matrix (`Dark` & `Light` themes). Click any `8-digit HEX` box to inspect full task details.
- **Right Panel (`deprecated.csv`)**: Lists overdue tasks needing review so you can extend their deadlines and restore them to `undone.csv`.
- **Bottom Panel**: Displays metadata, quadrant classification, dependency links (`Blocked by` / `Blocking`), and notes for the selected item.

---

## Key Features

- **Standard Notion Gantt CSV Support**: Parses `Name,Blocked by,Blocking,Date,Note,Tags,Urgency` (including UTF-8 BOM and Notion single-date or date-range strings like `May 12, 2025 → May 20, 2025` or `2025-05-12 -> 2025-05-20`).
- **Deterministic 8-Digit HEX IDs**: Generates consistent, collision-free MD5-based HEX identifiers per task so IDs stay stable across reloads.
- **Automatic Triage (`undone.csv` vs `deprecated.csv`)**:
  - Active tasks (`end_date >= today` or undated) $\rightarrow$ rendered on the ASCII matrix and saved to `undone.csv`.
  - Expired tasks (`end_date < today`) $\rightarrow$ saved to `deprecated.csv` and listed on the right panel.
- **One-Click Deadline Renewal**: Extend expired tasks by `+7 days` or a custom `YYYY-MM-DD` date directly from the GUI to move them back into `undone.csv`.
- **Dark Mode & Light Mode**: Built-in theme toggle on the toolbar (defaults to Dark Mode).
- **Pure ASCII Export**: Copy the rendered matrix directly to your clipboard for Markdown docs, terminal notes, or Notion callouts.
- **Zero External Dependencies**: Runs on Python's standard library (`tkinter`).

---

## Installation & Quick Start

### Prerequisites

- **Python 3.8+**
- *(Linux only)* If Tkinter is not included in your Python installation:

  ```bash
  sudo apt install python3-tk
  ```

### Run `matrxasen`

```bash
git clone https://github.com/<your-username>/matrxasen.git
cd matrxasen
python eisenhower_ascii.py
```

---

## Usage Guide

1. **Export from Notion**:
    Open your Notion Timeline / Gantt database $\rightarrow$ click `•••` $\rightarrow$ **Export** $\rightarrow$ **CSV**.
2. **Load Data**:
    Click **📂 Mở Notion CSV** (*Open Notion CSV*) to import your file, or click **🧪 Tạo dữ liệu mẫu** (*Generate Sample Data*) to test immediately with built-in sample tasks.
3. **Inspect Tasks**:
    Click any **8-digit HEX** code inside the ASCII matrix (or any row in the right-hand **Deprecated** list) to view its full details in the bottom panel.
4. **Renew Expired Tasks**:
    Select an expired item in the right panel and click **+7 ngày** (*+7 days*), or enter a target date (`YYYY-MM-DD`) and click **Gia hạn theo ngày nhập** (*Extend to custom date*). Both `undone.csv` and `deprecated.csv` update automatically.
5. **Switch Themes & Export**:
    Use **☀️ Light Mode / 🌙 Dark Mode** to toggle themes, or **📋 Copy ASCII** to copy the ASCII matrix to your clipboard.

---

## Coordinate Calculation Principles (CSV $\rightarrow$ 2D Matrix)

`matrxasen` maps each active task into normalized coordinates $[0.03,\ 0.97] \times [0.03,\ 0.97]$:

- **X-axis (`Urgency Score`)**: `0.0` (`non-urgent`, left) $\rightarrow$ `1.0` (`urgent`, right)
- **Y-axis (`Critical Score`)**: `0.0` (`non-critical`, bottom) $\rightarrow$ `1.0` (`critical`, top)

### 1. X-Axis: Urgency Score (`Urgency` + `Date`)

Urgency blends explicit labels from the **`Urgency`** column with deadline proximity from **`Date`** (`days_left = end_date - today`):

- **From `Urgency` ($U_{\text{text}}$)**:
  - `critical`, `asap`, `urgent`, `very high`, `p0` $\rightarrow 0.90$
  - `high`, `p1`, `soon` $\rightarrow 0.75$
  - `medium`, `normal`, `p2` $\rightarrow 0.50$
  - `low`, `non-urgent`, `p3`, `backlog` $\rightarrow 0.20$
  - Numeric values are normalized automatically from `1–5`, `1–10`, or `0–100` scales into $[0.05,\ 0.95]$.

- **From `Date` ($U_{\text{date}}$)**:
  - $\le 0$ days left (due today): `0.98`
  - $1 - 2$ days left: `0.88`
  - $3 - 7$ days left: `0.72`
  - $8 - 14$ days left: `0.52`
  - $15 - 30$ days left: `0.32`
  - $> 30$ days left: `0.15`
  - Undated tasks default to `0.50`.

- **Combined Score**:
  - Both `Urgency` and `Date` present:
    $$X = 0.65 \cdot U_{\text{text}} + 0.35 \cdot U_{\text{date}}$$
  - Only `Urgency`: $X = U_{\text{text}}$ | Only `Date`: $X = U_{\text{date}}$.

### 2. Y-Axis: Critical Score (`Tags` + `Name` + `Blocking`)

Criticality evaluates strategic importance and downstream dependency risk:

- **Keyword Baseline ($Y_{\text{base}}$, default `0.35`)**:
  - Critical keywords in `Tags` / `Name` (`critical`, `important`, `core`, `blocker`, `must`, `p0`, `p1`) $\rightarrow 0.82$
  - Low-impact keywords in `Tags` (`optional`, `nice to have`, `minor`, `trivial`, `low`, `p3`, `p4`) $\rightarrow 0.18$

- **Dependency Boost (`Blocking`)**:
  - If a task blocks $k$ other tasks ($k \ge 1$), its baseline increases to at least `0.60` plus `+0.10` per blocked task (up to `+0.30`, capped at `0.96`):
    $$Y = \min\Big(0.96,\ \max(Y_{\text{base}},\ 0.60) + 0.10 \cdot \min(k,\ 3)\Big)$$

### 3. Collision-Free ASCII Box Placement

- Tasks are placed in descending order of $(X + Y)$ so the most urgent and critical items claim their exact target coordinates first.
- Each `12×3` HEX box avoids axes, labels, and other boxes by selecting the nearest free slot—applying a `+1000` penalty to slots outside the item's true quadrant to preserve quadrant accuracy.

---

## Combining the Eisenhower Matrix & Gantt Chart Effectively

A **Gantt Chart** answers *"When do tasks run and what depends on what?"*, while the **Eisenhower Matrix** answers *"What deserves focus right now?"*. Combining both prevents busywork from masking critical-path bottlenecks.

| Quadrant | Gantt Chart Signal | Execution Strategy |
| :--- | :--- | :--- |
| **Q1: Critical & Urgent** *(Top-Right)* | Imminent deadlines and/or actively `Blocking` critical-path tasks. | **Do First.** Resolve immediately to unblock downstream work. |
| **Q2: Critical & Non-Urgent** *(Top-Left)* | High-impact milestones or `Blocking` prerequisites with healthy lead time. | **Schedule & Protect.** Block dedicated time on your Gantt chart before deadline decay pushes them into Q1. |
| **Q3: Non-Critical & Urgent** *(Bottom-Right)* | Tight deadlines with no `Blocking` impact and low-priority tags. | **Delegate or Batch.** Hand off where possible or clear in one short batch window. |
| **Q4: Non-Critical & Non-Urgent** *(Bottom-Left)* | Distant deadlines, optional tags, zero dependencies. | **Eliminate or Defer.** Move to backlog to keep your Gantt timeline focused. |

### Recommended Daily Workflow

1. **Morning Triage (`deprecated.csv`)**: Clear overdue items first—either renew their deadlines into `undone.csv` or drop them so your Gantt timeline stays honest.
2. **Unblock from Top to Bottom**: Prioritize HEX items near the top of the `critical` axis (`Blocking` tasks) to keep downstream Gantt bars moving.
3. **Prevent Q1 Overload**: If too many boxes crowd the top-right quadrant, add realistic buffer durations to upcoming Q2 tasks in Notion.
4. **Sync Back to Notion**: Since `undone.csv` and `deprecated.csv` preserve Notion's exact column schema, updated schedules can be reconciled directly with your Notion workspace.

---

## Project Structure

```text
matrxasen/
├── eisenhower_ascii.py   # Main Tkinter GUI, CSV parser, scoring & ASCII renderer
├── README.md             # Project documentation
├── undone.csv            # Auto-generated active tasks (created upon loading/saving)
└── deprecated.csv        # Auto-generated expired tasks (created upon loading/saving)
```

---

## License

GNU General Public License v3.0 (GPL-3.0).
