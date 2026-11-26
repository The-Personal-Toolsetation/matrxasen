import csv
import hashlib
import os
import re
import tkinter as tk
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from tkinter import filedialog, messagebox, ttk
from typing import Dict, List, Optional, Tuple


NOTION_HEADERS = ["Name", "Blocked by", "Blocking", "Date", "Note", "Tags", "Urgency"]

THEMES = {
  "dark": {
    "bg": "#0d1117",
    "surface": "#161b22",
    "surface2": "#21262d",
    "fg": "#e6edf3",
    "muted": "#8b949e",
    "border": "#30363d",
    "accent": "#58a6ff",
    "warn": "#f85149",
    "ascii_bg": "#0b0f14",
    "ascii_fg": "#c9d1d9",
    "hex_bg": "#1f2937",
    "hex_fg": "#79c0ff",
    "sel_bg": "#e3b341",
    "sel_fg": "#0d1117",
    "tree_sel": "#1f6feb",
  },
  "light": {
    "bg": "#f3f4f6",
    "surface": "#ffffff",
    "surface2": "#e5e7eb",
    "fg": "#111827",
    "muted": "#4b5563",
    "border": "#d1d5db",
    "accent": "#2563eb",
    "warn": "#b91c1c",
    "ascii_bg": "#fafafa",
    "ascii_fg": "#1f2937",
    "hex_bg": "#dbeafe",
    "hex_fg": "#1d4ed8",
    "sel_bg": "#f59e0b",
    "sel_fg": "#111827",
    "tree_sel": "#2563eb",
  },
}


@dataclass
class TaskItem:
  hex_id: str
  raw_row: Dict[str, str]
  name: str
  blocked_by: str
  blocking: str
  date_str: str
  note: str
  tags: str
  urgency_str: str
  start_date: Optional[date] = None
  end_date: Optional[date] = None
  urgency_score: float = 0.5   # 0.0 (non-urgent) -> 1.0 (urgent)
  critical_score: float = 0.5  # 0.0 (non-critical) -> 1.0 (critical)
  is_deprecated: bool = False
  box_pos: Optional[Tuple[int, int]] = None

  @property
  def quadrant_label(self) -> str:
    u = "Urgent" if self.urgency_score >= 0.5 else "Non-Urgent"
    c = "Critical" if self.critical_score >= 0.5 else "Non-Critical"
    return f"{c} & {u}"


def make_hex_id(name: str, index: int, existing: set) -> str:
  seed = f"{name.strip()}|{index}"
  digest = hashlib.md5(seed.encode("utf-8")).hexdigest().upper()[:8]
  salt = 0
  while digest in existing:
    salt += 1
    digest = hashlib.md5(f"{seed}|{salt}".encode("utf-8")).hexdigest().upper()[:8]
  existing.add(digest)
  return digest


def parse_single_date(text: str) -> Optional[date]:
  text = text.strip()
  if not text:
    return None
  text_clean = re.sub(r"\s+\d{1,2}:\d{2}(\s*[APap][Mm])?$", "", text).strip()
  text_clean = text_clean.split("T")[0].strip()

  formats = [
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%B %d, %Y",
    "%b %d, %Y",
    "%d %B %Y",
    "%d %b %Y",
  ]
  for fmt in formats:
    try:
      return datetime.strptime(text_clean, fmt).date()
    except ValueError:
      continue
  return None


def parse_notion_date(date_str: str) -> Tuple[Optional[date], Optional[date]]:
  if not date_str or not date_str.strip():
    return None, None
  parts = re.split(r"\s*(?:→|->|–|—)\s*", date_str.strip())
  if len(parts) == 1:
    dash_parts = re.split(r"\s+-\s+", date_str.strip())
    if len(dash_parts) >= 2:
      parts = dash_parts
  start = parse_single_date(parts[0])
  end = parse_single_date(parts[1]) if len(parts) > 1 else start
  if start and not end:
    end = start
  return start, end


def compute_scores(item: TaskItem, today: date) -> Tuple[float, float]:
  """Tính điểm Urgency (X: 0..1) và Criticality (Y: 0..1) từ dữ liệu CSV."""
  # --- 1. Urgency Score (X) ---
  u_text = item.urgency_str.lower().strip()
  u_score: Optional[float] = None

  num_match = re.search(r"(\d+(?:\.\d+)?)", u_text)
  if u_text in {"critical", "asap", "urgent", "very high", "cao", "khẩn", "khẩn cấp", "gấp", "p0"}:
    u_score = 0.90
  elif u_text in {"high", "p1", "soon"}:
    u_score = 0.75
  elif u_text in {"medium", "normal", "trung bình", "vừa", "p2"}:
    u_score = 0.50
  elif u_text in {"low", "non-urgent", "thấp", "không gấp", "p3", "backlog"}:
    u_score = 0.20
  elif num_match:
    val = float(num_match.group(1))
    if val <= 5:
      u_score = max(0.05, min(0.95, val / 5.0))
    elif val <= 10:
      u_score = max(0.05, min(0.95, val / 10.0))
    else:
      u_score = max(0.05, min(0.95, val / 100.0))
  elif u_text in {"", "none", "n/a", "không", "trống", "N/A"}:
    u_score = 0.50

  date_factor = 0.50
  if item.end_date is not None:
    days_left = (item.end_date - today).days
    if days_left <= 0:
      date_factor = 0.98
    elif days_left <= 2:
      date_factor = 0.88
    elif days_left <= 7:
      date_factor = 0.72
    elif days_left <= 14:
      date_factor = 0.52
    elif days_left <= 30:
      date_factor = 0.32
    else:
      date_factor = 0.15

  if u_score is None:
    final_u = date_factor
  elif item.end_date is not None:
    final_u = 0.65 * u_score + 0.35 * date_factor
  else:
    final_u = u_score

  # --- 2. Critical Score (Y) ---
  tags_lower = item.tags.lower()
  name_lower = item.name.lower()
  c_score = 0.35

  critical_keywords = ["critical", "important", "core", "blocker", "must", "p0", "p1", "quan trọng", "cốt lõi", "ưu tiên"]
  low_keywords = ["optional", "nice to have", "minor", "trivial", "low", "p3", "p4", "phụ"]

  if any(k in tags_lower or k in name_lower for k in critical_keywords):
    c_score = 0.82
  elif any(k in tags_lower for k in low_keywords):
    c_score = 0.18

  if item.blocking.strip():
    block_count = len([x for x in re.split(r"[,;]", item.blocking) if x.strip()])
    c_score = min(0.96, max(c_score, 0.60) + 0.10 * min(block_count, 3))

  return max(0.03, min(0.97, final_u)), max(0.03, min(0.97, c_score))


class AsciiEisenhowerRenderer:
  BOX_W = 12
  BOX_H = 3

  def __init__(self, width: int = 104, height: int = 33):
    self.width = width
    self.height = height
    self.mid_x = width // 2
    self.mid_y = height // 2

  def render(self, items: List[TaskItem]) -> Tuple[str, Dict[str, Tuple[int, int, int]]]:
    grid = [[" " for _ in range(self.width)] for _ in range(self.height)]
    occupied = [[False for _ in range(self.width)] for _ in range(self.height)]

    def put_text(r: int, c: int, text: str, lock: bool = True):
      for i, ch in enumerate(text):
        cc = c + i
        if 0 <= r < self.height and 0 <= cc < self.width:
          grid[r][cc] = ch
          if lock:
            occupied[r][cc] = True

    for r in range(2, self.height - 1):
      grid[r][self.mid_x] = "│"
      occupied[r][self.mid_x] = True

    for c in range(12, self.width - 8):
      grid[self.mid_y][c] = "─"
      occupied[self.mid_y][c] = True

    grid[self.mid_y][self.mid_x] = "┼"
    occupied[self.mid_y][self.mid_x] = True

    put_text(0, self.mid_x - 4, "critical")
    put_text(1, self.mid_x, "▲")
    put_text(self.height - 1, self.mid_x - 6, "non-critical")
    put_text(self.mid_y, 1, "non-urgent ")
    put_text(self.mid_y, self.width - 9, "► urgent")

    for r in (0, 1, self.height - 1):
      for c in range(self.mid_x - 7, self.mid_x + 7):
        if 0 <= c < self.width:
          occupied[r][c] = True

    hex_locations: Dict[str, Tuple[int, int, int]] = {}
    sorted_items = sorted(items, key=lambda x: (x.critical_score + x.urgency_score), reverse=True)

    for item in sorted_items:
      pos = self._find_best_slot(item, occupied)
      if pos is None:
        item.box_pos = None
        continue
      col, row = pos
      item.box_pos = (col, row)

      put_text(row, col, "┌──────────┐", lock=True)
      put_text(row + 1, col, f"│ {item.hex_id} │", lock=True)
      put_text(row + 2, col, "└──────────┘", lock=True)

      hex_locations[item.hex_id] = (row + 2, col + 2, col + 10)

    return "\n".join("".join(row) for row in grid), hex_locations

  def _can_place(self, col: int, row: int, occupied: List[List[bool]]) -> bool:
    if col < 1 or col + self.BOX_W >= self.width - 1:
      return False
    if row < 2 or row + self.BOX_H >= self.height - 1:
      return False
    for r in range(row, row + self.BOX_H):
      for c in range(col, col + self.BOX_W):
        if occupied[r][c]:
          return False
    return True

  def _same_quadrant(self, col: int, row: int, u_score: float, c_score: float) -> bool:
    center_c = col + self.BOX_W // 2
    center_r = row + self.BOX_H // 2
    return ((u_score >= 0.5) == (center_c > self.mid_x)) and ((c_score >= 0.5) == (center_r < self.mid_y))

  def _find_best_slot(self, item: TaskItem, occupied: List[List[bool]]) -> Optional[Tuple[int, int]]:
    target_c = int(1 + item.urgency_score * (self.width - self.BOX_W - 2))
    target_r = int(2 + (1.0 - item.critical_score) * (self.height - self.BOX_H - 3))

    candidates: List[Tuple[int, int, int]] = []
    for r in range(2, self.height - self.BOX_H - 1):
      for c in range(1, self.width - self.BOX_W - 1):
        if self._can_place(c, r, occupied):
          same_q = self._same_quadrant(c, r, item.urgency_score, item.critical_score)
          dist = abs(c - target_c) + abs(r - target_r) * 2
          penalty = 0 if same_q else 1000
          candidates.append((penalty + dist, c, r))

    if not candidates:
      return None
    candidates.sort(key=lambda t: t[0])
    return candidates[0][1], candidates[0][2]


class EisenhowerApp:
  def __init__(self, root: tk.Tk):
    self.root = root
    self.root.title("Notion Gantt -> ASCII Eisenhower Matrix")
    self.root.geometry("1360x840")
    self.root.minsize(1100, 700)

    self.style = ttk.Style()
    try:
      self.style.theme_use("clam")
    except tk.TclError:
      pass

    self.is_dark_mode = True
    self.tasks: List[TaskItem] = []
    self.task_by_hex: Dict[str, TaskItem] = {}
    self.csv_headers: List[str] = list(NOTION_HEADERS)
    self.current_dir: str = os.getcwd()
    self.selected_hex: Optional[str] = None
    self.renderer = AsciiEisenhowerRenderer(width=104, height=33)

    self._build_ui()
    self.apply_theme()

  def _build_ui(self):
    toolbar = ttk.Frame(self.root, padding=(8, 6))
    toolbar.pack(side=tk.TOP, fill=tk.X)

    ttk.Button(toolbar, text="📂 Mở Notion CSV", command=self.open_csv).pack(side=tk.LEFT, padx=3)
    ttk.Button(toolbar, text="🧪 Tạo dữ liệu mẫu", command=self.load_sample_data).pack(side=tk.LEFT, padx=3)
    ttk.Button(toolbar, text="💾 Lưu undone & deprecated", command=self.save_outputs).pack(side=tk.LEFT, padx=3)
    ttk.Button(toolbar, text="📋 Copy ASCII", command=self.copy_ascii).pack(side=tk.LEFT, padx=3)

    self.theme_btn = ttk.Button(toolbar, text="☀️ Light Mode", command=self.toggle_theme)
    self.theme_btn.pack(side=tk.LEFT, padx=(10, 3))

    self.status_var = tk.StringVar(value="Chưa tải CSV. Bấm 'Mở Notion CSV' hoặc 'Tạo dữ liệu mẫu'.")
    self.status_label = ttk.Label(toolbar, textvariable=self.status_var)
    self.status_label.pack(side=tk.RIGHT, padx=6)

    main_v_pane = ttk.PanedWindow(self.root, orient=tk.VERTICAL)
    main_v_pane.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 8))

    top_h_pane = ttk.PanedWindow(main_v_pane, orient=tk.HORIZONTAL)
    main_v_pane.add(top_h_pane, weight=4)

    matrix_frame = ttk.LabelFrame(
      top_h_pane,
      text=" Ma trận Eisenhower ASCII (Click vào mã HEX 8 chữ số để xem chi tiết) ",
      padding=4,
    )
    top_h_pane.add(matrix_frame, weight=4)

    self.ascii_text = tk.Text(
      matrix_frame,
      font=("Consolas", 10),
      wrap=tk.NONE,
      relief=tk.FLAT,
      borderwidth=0,
      cursor="arrow",
      padx=8,
      pady=6,
    )
    y_scroll = ttk.Scrollbar(matrix_frame, orient=tk.VERTICAL, command=self.ascii_text.yview)
    x_scroll = ttk.Scrollbar(matrix_frame, orient=tk.HORIZONTAL, command=self.ascii_text.xview)
    self.ascii_text.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)

    self.ascii_text.grid(row=0, column=0, sticky="nsew")
    y_scroll.grid(row=0, column=1, sticky="ns")
    x_scroll.grid(row=1, column=0, sticky="ew")
    matrix_frame.rowconfigure(0, weight=1)
    matrix_frame.columnconfigure(0, weight=1)

    dep_frame = ttk.LabelFrame(top_h_pane, text=" Item hết hạn (deprecated.csv) ", padding=6)
    top_h_pane.add(dep_frame, weight=2)

    self.dep_hint_label = ttk.Label(
      dep_frame,
      text="Các item quá hạn cần kiểm tra để gia hạn\n(gia hạn xong sẽ chuyển sang undone.csv):",
      justify=tk.LEFT,
    )
    self.dep_hint_label.pack(anchor=tk.W, pady=(0, 6))

    cols = ("hex", "name", "date")
    self.dep_tree = ttk.Treeview(dep_frame, columns=cols, show="headings", selectmode="browse")
    self.dep_tree.heading("hex", text="HEX ID")
    self.dep_tree.heading("name", text="Tên Task")
    self.dep_tree.heading("date", text="Hạn cũ")
    self.dep_tree.column("hex", width=85, anchor=tk.CENTER)
    self.dep_tree.column("name", width=165, anchor=tk.W)
    self.dep_tree.column("date", width=110, anchor=tk.CENTER)

    dep_scroll = ttk.Scrollbar(dep_frame, orient=tk.VERTICAL, command=self.dep_tree.yview)
    self.dep_tree.configure(yscrollcommand=dep_scroll.set)
    self.dep_tree.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
    self.dep_tree.bind("<<TreeviewSelect>>", self._on_dep_select)

    renew_box = ttk.LabelFrame(dep_frame, text=" Gia hạn item đang chọn ", padding=6)
    renew_box.pack(side=tk.BOTTOM, fill=tk.X, pady=(6, 0))

    row1 = ttk.Frame(renew_box)
    row1.pack(fill=tk.X, pady=2)
    ttk.Label(row1, text="Ngày mới (YYYY-MM-DD):").pack(side=tk.LEFT)
    self.renew_date_var = tk.StringVar(value=(date.today() + timedelta(days=7)).strftime("%Y-%m-%d"))
    self.renew_entry = ttk.Entry(row1, textvariable=self.renew_date_var, width=13)
    self.renew_entry.pack(side=tk.RIGHT)

    row2 = ttk.Frame(renew_box)
    row2.pack(fill=tk.X, pady=(4, 0))
    ttk.Button(row2, text="+7 ngày", command=lambda: self.renew_selected_deprecated(7)).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 3))
    ttk.Button(row2, text="Gia hạn theo ngày nhập", command=lambda: self.renew_selected_deprecated(None)).pack(side=tk.LEFT, expand=True, fill=tk.X)

    detail_frame = ttk.LabelFrame(
      main_v_pane,
      text=" Thông tin chi tiết Eisenhower Item đang chọn (Active -> undone.csv) ",
      padding=8,
    )
    main_v_pane.add(detail_frame, weight=1)

    self.detail_text = tk.Text(
      detail_frame,
      height=8,
      font=("Consolas", 10),
      wrap=tk.WORD,
      relief=tk.FLAT,
      borderwidth=0,
      state=tk.DISABLED,
    )
    detail_scroll = ttk.Scrollbar(detail_frame, orient=tk.VERTICAL, command=self.detail_text.yview)
    self.detail_text.configure(yscrollcommand=detail_scroll.set)
    self.detail_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    detail_scroll.pack(side=tk.RIGHT, fill=tk.Y)

  # ------------------------------------------------------------------
  # Theme Management (Dark Mode / Light Mode)
  # ------------------------------------------------------------------
  def toggle_theme(self):
    self.is_dark_mode = not self.is_dark_mode
    self.apply_theme()
    self.refresh_views()

  def apply_theme(self):
    t = THEMES["dark" if self.is_dark_mode else "light"]
    self.theme_btn.configure(text="☀️ Light Mode" if self.is_dark_mode else "🌙 Dark Mode")

    self.root.configure(bg=t["bg"])
    self.style.configure(".", background=t["bg"], foreground=t["fg"], bordercolor=t["border"])
    self.style.configure("TFrame", background=t["bg"])
    self.style.configure("TPanedwindow", background=t["bg"])
    self.style.configure("TLabel", background=t["bg"], foreground=t["fg"])
    self.style.configure("TLabelframe", background=t["surface"], bordercolor=t["border"])
    self.style.configure("TLabelframe.Label", background=t["surface"], foreground=t["accent"], font=("Segoe UI", 9, "bold"))

    self.style.configure(
      "TButton",
      background=t["surface2"],
      foreground=t["fg"],
      bordercolor=t["border"],
      padding=(8, 4),
    )
    self.style.map(
      "TButton",
      background=[("active", t["border"]), ("pressed", t["accent"])],
      foreground=[("pressed", t["sel_fg"])],
    )

    self.style.configure(
      "TEntry",
      fieldbackground=t["surface2"],
      foreground=t["fg"],
      insertcolor=t["fg"],
      bordercolor=t["border"],
    )

    self.style.configure(
      "Treeview",
      background=t["surface"],
      fieldbackground=t["surface"],
      foreground=t["fg"],
      bordercolor=t["border"],
      rowheight=24,
    )
    self.style.configure(
      "Treeview.Heading",
      background=t["surface2"],
      foreground=t["fg"],
      bordercolor=t["border"],
      font=("Segoe UI", 9, "bold"),
    )
    self.style.map(
      "Treeview",
      background=[("selected", t["tree_sel"])],
      foreground=[("selected", "#ffffff")],
    )

    self.style.configure("Vertical.TScrollbar", background=t["surface2"], troughcolor=t["bg"], bordercolor=t["border"], arrowcolor=t["fg"])
    self.style.configure("Horizontal.TScrollbar", background=t["surface2"], troughcolor=t["bg"], bordercolor=t["border"], arrowcolor=t["fg"])

    self.ascii_text.configure(bg=t["ascii_bg"], fg=t["ascii_fg"], insertbackground=t["fg"])
    self.detail_text.configure(bg=t["surface"], fg=t["fg"], insertbackground=t["fg"])
    self.status_label.configure(foreground=t["muted"])
    self.dep_hint_label.configure(foreground=t["warn"], background=t["surface"])

  # ------------------------------------------------------------------
  # Data Loading & Exporting
  # ------------------------------------------------------------------
  def open_csv(self):
    filepath = filedialog.askopenfilename(
      title="Chọn file CSV xuất từ Notion Gantt",
      filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
    )
    if not filepath:
      return
    self.current_dir = os.path.dirname(filepath)
    try:
      with open(filepath, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        headers = list(reader.fieldnames or NOTION_HEADERS)
        rows = list(reader)
    except Exception as exc:
      messagebox.showerror("Lỗi đọc CSV", f"Không thể đọc file:\n{exc}")
      return

    self._load_rows(rows, headers)
    self.save_outputs(silent=True)
    self.status_var.set(f"Đã tải {len(self.tasks)} task từ {os.path.basename(filepath)} | Đã lưu undone.csv & deprecated.csv")

  def load_sample_data(self):
    today = date.today()
    d = lambda offset: (today + timedelta(days=offset)).strftime("%Y-%m-%d")
    sample_rows = [
      {"Name": "Khắc phục lỗi sập Production DB", "Blocked by": "", "Blocking": "Release v2.0, QA Testing", "Date": f"{d(-1)} → {d(1)}", "Note": "CPU spike 100%, cần xử lý ngay", "Tags": "Critical, Backend", "Urgency": "Urgent"},
      {"Name": "Hoàn thiện tài liệu kiến trúc hệ thống", "Blocked by": "", "Blocking": "Onboarding Dev mới", "Date": f"{d(0)} → {d(20)}", "Note": "Tài liệu chuẩn cho quý tới", "Tags": "Important, Architecture", "Urgency": "Low"},
      {"Name": "Trả lời email đối tác gửi báo giá", "Blocked by": "", "Blocking": "", "Date": d(1), "Note": "Chốt trước 5h chiều mai", "Tags": "Admin", "Urgency": "High"},
      {"Name": "Dọn dẹp thư mục Google Drive cũ", "Blocked by": "", "Blocking": "", "Date": d(40), "Note": "Làm khi rảnh", "Tags": "Optional, Cleanup", "Urgency": "Low"},
      {"Name": "Kiểm thử tích hợp cổng thanh toán", "Blocked by": "Khắc phục lỗi sập Production DB", "Blocking": "Release v2.0", "Date": f"{d(1)} → {d(3)}", "Note": "Kiểm tra sandbox và webhook", "Tags": "Critical, QA", "Urgency": "High"},
      {"Name": "Nâng cấp chứng chỉ SSL Staging", "Blocked by": "", "Blocking": "", "Date": d(-5), "Note": "Đã quá hạn gia hạn chứng chỉ", "Tags": "Critical, DevOps", "Urgency": "Urgent"},
      {"Name": "Review PR giao diện Dashboard", "Blocked by": "", "Blocking": "", "Date": d(-2), "Note": "Chờ merge vào main", "Tags": "Frontend", "Urgency": "Medium"},
      {"Name": "Lập kế hoạch OKR Quý sau", "Blocked by": "", "Blocking": "Sprint Planning", "Date": d(18), "Note": "Thảo luận cùng Tech Lead", "Tags": "Important, Planning", "Urgency": "Medium"},
    ]
    self._load_rows(sample_rows, list(NOTION_HEADERS))
    self.save_outputs(silent=True)
    self.status_var.set("Đã nạp dữ liệu mẫu & xuất undone.csv / deprecated.csv.")

  def _load_rows(self, rows: List[Dict[str, str]], headers: List[str]):
    self.csv_headers = headers
    self.tasks.clear()
    self.task_by_hex.clear()
    existing_ids = set()
    today = date.today()

    for idx, row in enumerate(rows):
      name = (row.get("Name") or f"Task_{idx+1}").strip()
      hex_id = make_hex_id(name, idx, existing_ids)
      date_str = (row.get("Date") or "").strip()
      start_d, end_d = parse_notion_date(date_str)

      item = TaskItem(
        hex_id=hex_id,
        raw_row=dict(row),
        name=name,
        blocked_by=(row.get("Blocked by") or "").strip(),
        blocking=(row.get("Blocking") or "").strip(),
        date_str=date_str,
        note=(row.get("Note") or "").strip(),
        tags=(row.get("Tags") or "").strip(),
        urgency_str=(row.get("Urgency") or "").strip(),
        start_date=start_d,
        end_date=end_d,
      )
      item.is_deprecated = (end_d is not None and end_d < today)
      item.urgency_score, item.critical_score = compute_scores(item, today)

      self.tasks.append(item)
      self.task_by_hex[hex_id] = item

    self.selected_hex = None
    self.refresh_views()

  def save_outputs(self, silent: bool = False):
    if not self.tasks:
      if not silent:
        messagebox.showinfo("Thông báo", "Chưa có dữ liệu để lưu.")
      return

    undone_path = os.path.join(self.current_dir, "undone.csv")
    deprecated_path = os.path.join(self.current_dir, "deprecated.csv")

    undone_items = [t for t in self.tasks if not t.is_deprecated]
    dep_items = [t for t in self.tasks if t.is_deprecated]

    try:
      self._write_csv(undone_path, undone_items)
      self._write_csv(deprecated_path, dep_items)
    except Exception as exc:
      messagebox.showerror("Lỗi lưu file", f"Không thể lưu CSV:\n{exc}")
      return

    if not silent:
      messagebox.showinfo(
        "Đã lưu thành công",
        f"Đã lưu:\n• {undone_path} ({len(undone_items)} items)\n• {deprecated_path} ({len(dep_items)} items)",
      )

  def _write_csv(self, path: str, items: List[TaskItem]):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
      writer = csv.DictWriter(f, fieldnames=self.csv_headers, extrasaction="ignore")
      writer.writeheader()
      for item in items:
        writer.writerow(item.raw_row)

  # ------------------------------------------------------------------
  # Rendering & Interaction
  # ------------------------------------------------------------------
  def refresh_views(self):
    t = THEMES["dark" if self.is_dark_mode else "light"]
    active_items = [x for x in self.tasks if not x.is_deprecated]
    dep_items = [x for x in self.tasks if x.is_deprecated]

    ascii_str, hex_locs = self.renderer.render(active_items)
    self.ascii_text.configure(state=tk.NORMAL)
    self.ascii_text.delete("1.0", tk.END)
    self.ascii_text.insert("1.0", ascii_str)

    for tag in list(self.ascii_text.tag_names()):
      if tag.startswith("hex_"):
        self.ascii_text.tag_delete(tag)

    for hex_id, (line_no, c_start, c_end) in hex_locs.items():
      tag_name = f"hex_{hex_id}"
      self.ascii_text.tag_add(tag_name, f"{line_no}.{c_start}", f"{line_no}.{c_end}")
      is_selected = (hex_id == self.selected_hex)
      self.ascii_text.tag_config(
        tag_name,
        foreground=t["sel_fg"] if is_selected else t["hex_fg"],
        background=t["sel_bg"] if is_selected else t["hex_bg"],
        font=("Consolas", 10, "bold"),
      )
      self.ascii_text.tag_bind(tag_name, "<Button-1>", lambda e, hid=hex_id: self.select_item(hid))
      self.ascii_text.tag_bind(tag_name, "<Enter>", lambda e: self.ascii_text.configure(cursor="hand2"))
      self.ascii_text.tag_bind(tag_name, "<Leave>", lambda e: self.ascii_text.configure(cursor="arrow"))

    self.ascii_text.configure(state=tk.DISABLED)

    for row_id in self.dep_tree.get_children():
      self.dep_tree.delete(row_id)
    for item in dep_items:
      date_disp = item.end_date.strftime("%Y-%m-%d") if item.end_date else item.date_str
      self.dep_tree.insert("", tk.END, iid=item.hex_id, values=(item.hex_id, item.name, date_disp))

    if self.selected_hex and self.selected_hex in self.task_by_hex:
      self._show_details(self.task_by_hex[self.selected_hex])
    else:
      self._show_details(None)

  def select_item(self, hex_id: str):
    self.selected_hex = hex_id
    self.refresh_views()

  def _on_dep_select(self, _event):
    sel = self.dep_tree.selection()
    if sel:
      self.selected_hex = sel[0]
      self._show_details(self.task_by_hex.get(self.selected_hex))

  def _show_details(self, item: Optional[TaskItem]):
    self.detail_text.configure(state=tk.NORMAL)
    self.detail_text.delete("1.0", tk.END)
    if item is None:
      self.detail_text.insert("1.0", "Chọn một mã HEX 8 chữ số trên ma trận ASCII (hoặc chọn item hết hạn bên phải) để xem chi tiết.")
    else:
      status = "DEPRECATED (Hết hạn - deprecated.csv)" if item.is_deprecated else "ACTIVE (Còn hạn - undone.csv)"
      lines = [
        f"HEX ID    : {item.hex_id}  |  Trạng thái: {status}",
        f"Name    : {item.name}",
        f"Quadrant  : {item.quadrant_label}  (Urgency={item.urgency_score:.2f}, Critical={item.critical_score:.2f})",
        f"Date    : {item.date_str or '(Không có)'}   |   Urgency: {item.urgency_str or '(Trống)'}   |   Tags: {item.tags or '(Trống)'}",
        f"Blocked by  : {item.blocked_by or '(Không)'}   |   Blocking: {item.blocking or '(Không)'}",
        f"Note    : {item.note or '(Không có ghi chú)'}",
      ]
      self.detail_text.insert("1.0", "\n".join(lines))
    self.detail_text.configure(state=tk.DISABLED)

  def renew_selected_deprecated(self, add_days: Optional[int]):
    sel = self.dep_tree.selection()
    if not sel:
      messagebox.showwarning("Chưa chọn item", "Hãy chọn một item hết hạn ở danh sách bên phải để gia hạn.")
      return

    hex_id = sel[0]
    item = self.task_by_hex.get(hex_id)
    if not item:
      return

    today = date.today()
    if add_days is not None:
      new_end = today + timedelta(days=add_days)
    else:
      new_end = parse_single_date(self.renew_date_var.get())
      if new_end is None:
        messagebox.showerror("Sai định dạng ngày", "Vui lòng nhập ngày theo định dạng YYYY-MM-DD (vd: 2026-05-01).")
        return

    if new_end < today:
      messagebox.showwarning("Ngày không hợp lệ", "Ngày gia hạn mới phải từ hôm nay trở đi.")
      return

    start_str = (item.start_date or today).strftime("%Y-%m-%d")
    end_str = new_end.strftime("%Y-%m-%d")
    item.end_date = new_end
    item.date_str = f"{start_str} → {end_str}" if item.start_date and item.start_date <= new_end else end_str
    item.raw_row["Date"] = item.date_str
    item.is_deprecated = False
    item.urgency_score, item.critical_score = compute_scores(item, today)

    self.selected_hex = item.hex_id
    self.refresh_views()
    self.save_outputs(silent=True)
    self.status_var.set(f"Đã gia hạn [{item.hex_id}] {item.name} tới {end_str} và chuyển sang undone.csv.")

  def copy_ascii(self):
    content = self.ascii_text.get("1.0", tk.END).rstrip()
    if not content:
      return
    self.root.clipboard_clear()
    self.root.clipboard_append(content)
    self.status_var.set("Đã copy ma trận ASCII vào clipboard.")


def main():
  root = tk.Tk()
  EisenhowerApp(root)
  root.mainloop()


if __name__ == "__main__":
  main()