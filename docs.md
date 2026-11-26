# Notion Gantt to ASCII Eisenhower Matrix

A lightweight Python GUI application (built with standard-library **Tkinter**) that transforms a **Notion Timeline / Gantt CSV export** into an interactive **ASCII Eisenhower Matrix**, where each task is represented by a deterministic **8-digit HEX ID**.

It includes **Dark Mode / Light Mode**, automatic expiration triage into `undone.csv` and `deprecated.csv`, clickable ASCII task inspection, and one-click deadline renewal.

---

## 1. Requirements & Installation

- **Python 3.8+** (uses only Python standard library modules: `tkinter`, `csv`, `hashlib`, `datetime`, `re`, `os`, `dataclasses` — zero third-party dependencies).
- *Linux users*: if Tkinter is not pre-installed, run:

  ```bash
  sudo apt install python3-tk
  ```

Run the application:

```bash
python eisenhower_ascii.py
```

---

## 2. How to Use

### Step 1: Export CSV from Notion Gantt

1. Open your Timeline / Gantt view in Notion.
2. Click `•••` (top-right corner) → **Export** → choose **CSV**.
3. Ensure the CSV uses the standard Notion Gantt columns:

   ```csv
   Name,Blocked by,Blocking,Date,Note,Tags,Urgency
   ```

### Step 2: Load Data into the App

- Click **📂 Mở Notion CSV** (*Open Notion CSV*) to import your exported file, or click **🧪 Tạo dữ liệu mẫu** (*Generate Sample Data*) to explore with built-in test tasks.
- Upon loading, the tool automatically splits tasks into two Notion-compatible CSV files inside the same directory as the source file:
  - `undone.csv`: Active tasks (due today, in the future, or without a due date).
  - `deprecated.csv`: Overdue tasks (`end_date < today`).

### Step 3: Interact with the Workspace

- **ASCII Eisenhower Matrix (Left Pane)**:
  - Each active task appears as an 8-digit HEX box (`┌──────────┐ / │ 1A2B3C4D │ / └──────────┘`).
  - **Click any HEX code** directly inside the ASCII canvas to highlight it and inspect full task metadata in the bottom panel.
- **Expired Tasks Panel (Right Pane)**:
  - Lists all overdue items stored in `deprecated.csv`.
  - Select an item and click **+7 ngày** (*+7 days*), or enter a custom `YYYY-MM-DD` date and click **Gia hạn theo ngày nhập** (*Extend to custom date*) to move the task back into `undone.csv` and re-render the matrix.
- **Theme Switcher**: Click **☀️ Light Mode / 🌙 Dark Mode** on the toolbar to toggle themes at any time.
- **Export ASCII**: Click **📋 Copy ASCII** to copy the pure-text matrix to your clipboard for Markdown docs, Notion callouts, or terminal notes.

---

## 3. Coordinate Calculation Principles (CSV → 2D Axes)

Every active task is mapped onto a normalized 2D coordinate space $[0.03,\ 0.97] \times [0.03,\ 0.97]$:

- **X-axis (`Urgency Score`)**: `0.0` (`non-urgent`, left) $\rightarrow$ `1.0` (`urgent`, right)
- **Y-axis (`Critical Score`)**: `0.0` (`non-critical`, bottom) $\rightarrow$ `1.0` (`critical`, top)

### 3.1. X-Axis: Urgency Score (`Urgency` + `Date`)

Urgency combines explicit priority labels from the **`Urgency`** column with deadline proximity derived from **`Date`** (`days_left = end_date - today`):

1. **Text / Numeric Score from `Urgency` ($U_{\text{text}}$)**:
   - `critical`, `asap`, `urgent`, `very high`, `p0` (and Vietnamese equivalents) $\rightarrow 0.90$
   - `high`, `p1`, `soon` $\rightarrow 0.75$
   - `medium`, `normal`, `p2` $\rightarrow 0.50$
   - `low`, `non-urgent`, `p3`, `backlog` $\rightarrow 0.20$
   - Numeric values: automatically normalized against `1–5`, `1–10`, or `0–100` scales into $[0.05,\ 0.95]$.

2. **Deadline Proximity Score from `Date` ($U_{\text{date}}$)**:
   - $\le 0$ days remaining (due today): `0.98`
   - $1 - 2$ days remaining: `0.88`
   - $3 - 7$ days remaining: `0.72`
   - $8 - 14$ days remaining: `0.52`
   - $15 - 30$ days remaining: `0.32`
   - $> 30$ days remaining: `0.15`
   - No date specified: defaults to `0.50`

3. **Combined X-Axis Formula**:
   - When both `Urgency` and `Date` are present:
     $$X = 0.65 \cdot U_{\text{text}} + 0.35 \cdot U_{\text{date}}$$
   - When only `Urgency` is present: $X = U_{\text{text}}$.
   - When only `Date` is present: $X = U_{\text{date}}$.

> **Expiration Rule**: If `end_date < today`, the item is flagged as `deprecated` and routed to `deprecated.csv` instead of being plotted on the active matrix.

### 3.2. Y-Axis: Critical Score (`Tags` + `Name` + `Blocking`)

Criticality measures strategic impact and downstream dependency risk:

1. **Keyword Baseline from `Tags` & `Name` ($Y_{\text{base}}$)** *(default: `0.35`)*:
   - High-impact keywords (`critical`, `important`, `core`, `blocker`, `must`, `p0`, `p1`) $\rightarrow 0.82$
   - Low-impact keywords (`optional`, `nice to have`, `minor`, `trivial`, `low`, `p3`, `p4`) $\rightarrow 0.18$

2. **Dependency Multiplier from `Blocking`**:
   - Any task actively blocking $k$ downstream tasks ($k \ge 1$) represents a bottleneck on the Gantt chart. Its baseline rises to at least `0.60`, plus `+0.10` per blocked task (capped at `+0.30`, maximum score `0.96`):
     $$Y = \min\Big(0.96,\ \max(Y_{\text{base}},\ 0.60) + 0.10 \cdot \min(k,\ 3)\Big)$$

### 3.3. Deterministic 8-Digit HEX ID & Collision-Free ASCII Placement

- **8-Digit HEX ID**: Generated from an uppercase MD5 prefix (`MD5(Name | row_index)[:8]`), with collision salting so IDs stay consistent across reloads.
- **Priority Placement**: Tasks are sorted by $(X + Y)$ descending so the highest-priority items claim their exact target coordinates first.
- **Quadrant-Preserving Collision Avoidance**: If a target slot overlaps an axis line, axis label, or another `12×3` HEX box, the renderer searches for the nearest available grid cell—applying a `+1000` distance penalty to cells outside the task's true quadrant so items remain visually accurate.

---

## 4. Principles for Combining the Eisenhower Matrix & Gantt Chart Effectively

A **Gantt Chart** excels at answering *"When does work happen and in what sequence?"*, while the **Eisenhower Matrix** excels at answering *"What deserves attention right now?"*. Using both together prevents the common trap of being busy without unblocking real progress.

### 4.1. Quadrant-by-Quadrant Action Strategy

| Quadrant | Gantt Chart Signature | Recommended Action |
| :--- | :--- | :--- |
| **Q1: Critical & Urgent** *(Top-Right)* | Imminent deadlines and/or tasks actively `Blocking` critical-path items. | **Do First.** Execute immediately to prevent cascading delays across dependent tasks. |
| **Q2: Critical & Non-Urgent** *(Top-Left)* | Strategic milestones or foundational tasks `Blocking` future phases, with generous lead time. | **Schedule & Protect.** Reserve dedicated focus blocks on your Gantt timeline *before* deadline decay pushes them into Q1. |
| **Q3: Non-Critical & Urgent** *(Bottom-Right)* | Short deadlines with no `Blocking` impact and non-critical tags. | **Delegate or Batch.** Hand off if possible, or group into a single low-energy timebox at the end of the day. |
| **Q4: Non-Critical & Non-Urgent** *(Bottom-Left)* | Distant deadlines, optional tags, zero downstream dependencies. | **Eliminate or Defer.** Remove from the active sprint or keep in backlog so your Gantt chart stays uncluttered. |

### 4.2. Recommended Daily & Weekly Workflow

1. **5-Minute Daily Triage with `deprecated.csv`**:
   - Never leave overdue tasks silently rotting on a Gantt timeline—they distort project velocity.
   - Review every item in the right-hand **Deprecated** list each morning: either **extend its deadline** (moving it back into `undone.csv`) or drop it from your active plan.
2. **Clear Bottlenecks from the Top Down**:
   - Tasks positioned highest on the `critical` axis typically have populated `Blocking` fields. Clearing those HEX items first unlocks multiple downstream Gantt bars at once.
3. **Monitor Q1 Overcrowding (Firefighting Indicator)**:
   - If most boxes cluster in the **top-right (Q1)** quadrant, your Gantt schedule lacks realistic time buffers. Adjust start dates or durations on upcoming Q2 items earlier.
4. **Close the Loop with Notion**:
   - Because `undone.csv` and `deprecated.csv` preserve Notion's exact CSV schema, you can re-import or reconcile updated deadlines back into your Notion workspace after each planning session.

```
