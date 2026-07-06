import json
import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk
from pathlib import Path

import pandas as pd

from .claude_normalizer import ClaudeNormalizer
from .config import AppConfig
from .exceptions import GeocoderError
from .file_io import read_input, write_output
from .geocode_pipeline import GeocodePipeline
from .kakao_client import KakaoLocalClient
from .models import AddressRecord, GeoStatus

try:
    import sv_ttk  # Windows 11 풍 모던 테마 (light/dark)
except ImportError:  # 테마 라이브러리가 없어도 기본 모양으로 동작
    sv_ttk = None


# ── 디자인 토큰 (밝은 테마 + 파랑 포인트) ─────────────────────────────
UI_FONT_FAMILY = "맑은 고딕"
MONO_FONT_FAMILY = "Consolas"
ACCENT = "#0067c0"        # 파랑 포인트
INK = "#1b1b1f"           # 본문 글자
SUBTLE = "#5f6368"        # 보조 글자
FIELD_BG = "#ffffff"      # 입력/로그 배경
CARD_BG = "#f6f8fb"       # 카드 배경
OK_GREEN = "#0f7b3f"      # 성공
WARN_GRAY = "#6b7075"     # 미발견
ERR_RED = "#c5221f"       # 오류
STRIPE = "#f3f6fb"        # 표 줄무늬


def get_app_dir() -> Path:
    """Get directory where the app (or exe) is located."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent.parent


CONFIG_FILE = get_app_dir() / "config.json"


def load_saved_keys() -> dict:
    """Load saved API keys from config.json."""
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_keys(kakao_key: str, anthropic_key: str):
    """Save API keys to config.json for reuse."""
    data = {"kakao_rest_api_key": kakao_key, "anthropic_api_key": anthropic_key}
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


class GeocoderApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("한국어 주소 지오코딩 엔진 v1.1")
        self.root.geometry("900x860")
        self.root.minsize(780, 720)
        self.root.resizable(True, True)

        self.is_running = False
        self.stop_requested = False
        self.df = None
        self.columns = []

        self._apply_theme()
        self._build_ui()
        self._restyle_tk_widgets()
        self._center_window()
        self._load_saved_keys()

    # ── 테마 / 스타일 ──────────────────────────────────────────────
    def _apply_theme(self):
        """모던 테마 + 한글 폰트 + 파랑 강조 스타일을 적용한다."""
        if sv_ttk is not None:
            sv_ttk.set_theme("light")

        # 전역 기본 폰트를 맑은 고딕으로 (named font 수정 → 대부분 위젯에 전파)
        for name, size in (("TkDefaultFont", 10), ("TkTextFont", 10),
                            ("TkMenuFont", 10), ("TkHeadingFont", 10)):
            try:
                tkfont.nametofont(name).configure(family=UI_FONT_FAMILY, size=size)
            except tk.TclError:
                pass

        self.font_ui = (UI_FONT_FAMILY, 10)
        self.font_title = (UI_FONT_FAMILY, 18, "bold")
        self.font_sub = (UI_FONT_FAMILY, 9)
        self.font_section = (UI_FONT_FAMILY, 10, "bold")
        self.font_mono = (MONO_FONT_FAMILY, 9)

        style = ttk.Style()
        # sv-ttk가 자체 폰트를 지정하므로 주요 스타일에 한글 폰트를 덮어씌운다
        for s in ("TLabel", "TButton", "TCheckbutton", "TEntry", "TCombobox",
                  "TMenubutton", "TNotebook.Tab", "TLabelframe.Label",
                  "Accent.TButton", "Treeview"):
            try:
                style.configure(s, font=self.font_ui)
            except tk.TclError:
                pass
        try:
            style.configure("Treeview", rowheight=27, fieldbackground=FIELD_BG)
            style.configure("Treeview.Heading", font=(UI_FONT_FAMILY, 10, "bold"))
            style.configure("Title.TLabel", font=self.font_title, foreground=INK)
            style.configure("Sub.TLabel", font=self.font_sub, foreground=SUBTLE)
            style.configure("Section.TLabelframe.Label", font=self.font_section,
                            foreground=ACCENT)
            style.configure("Hint.TLabel", font=self.font_sub, foreground=SUBTLE)
        except tk.TclError:
            pass

    def _restyle_tk_widgets(self):
        """sv-ttk가 손대지 않는 tk 위젯(Text 등)에 색을 맞춘다."""
        for txt in (getattr(self, "log_text", None), getattr(self, "text_input", None)):
            if txt is not None:
                txt.configure(bg=FIELD_BG, fg=INK, insertbackground=INK,
                              relief="flat", borderwidth=1,
                              highlightthickness=1, highlightbackground="#d7dbe0",
                              highlightcolor=ACCENT, padx=8, pady=6)
        # 결과표 상태별 색상 태그
        if getattr(self, "result_tree", None) is not None:
            self.result_tree.tag_configure("odd", background=STRIPE)
            self.result_tree.tag_configure("ok", foreground=OK_GREEN)
            self.result_tree.tag_configure("norm", foreground=ACCENT)
            self.result_tree.tag_configure("none", foreground=WARN_GRAY)
            self.result_tree.tag_configure("err", foreground=ERR_RED)

    def _center_window(self):
        self.root.update_idletasks()
        w, h = 900, 860
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x, y = (sw - w) // 2, max(0, (sh - h) // 2 - 20)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    # ── 화면 구성 ─────────────────────────────────────────────────
    def _build_ui(self):
        main = ttk.Frame(self.root, padding=18)
        main.pack(fill="both", expand=True)

        # ── 헤더 ──
        header = ttk.Frame(main)
        header.pack(fill="x", pady=(0, 14))
        ttk.Label(header, text="🗺  한국어 주소 지오코딩", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="카카오 검색 + Claude AI 보정으로 비정형 주소·장소명을 좌표로 변환합니다",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        # ── ① API 키 ──
        api_frame = ttk.LabelFrame(main, text="  ①  API 키  ", padding=12,
                                   style="Section.TLabelframe")
        api_frame.pack(fill="x", pady=(0, 10))
        api_frame.columnconfigure(1, weight=1)

        ttk.Label(api_frame, text="카카오 REST API Key").grid(
            row=0, column=0, sticky="w", pady=3, padx=(0, 8)
        )
        self.kakao_key_var = tk.StringVar()
        self.kakao_entry = ttk.Entry(
            api_frame, textvariable=self.kakao_key_var, show="●"
        )
        self.kakao_entry.grid(row=0, column=1, pady=3, sticky="ew")

        ttk.Label(api_frame, text="Anthropic API Key").grid(
            row=1, column=0, sticky="w", pady=3, padx=(0, 8)
        )
        self.anthropic_key_var = tk.StringVar()
        self.anthropic_entry = ttk.Entry(
            api_frame, textvariable=self.anthropic_key_var, show="●"
        )
        self.anthropic_entry.grid(row=1, column=1, pady=3, sticky="ew")

        self.save_keys_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            api_frame, text="API 키 저장 (다음 실행 시 자동 입력)", variable=self.save_keys_var
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))

        # ── ② 옵션 ──
        opt_frame = ttk.LabelFrame(main, text="  ②  옵션  ", padding=12,
                                   style="Section.TLabelframe")
        opt_frame.pack(fill="x", pady=(0, 10))

        self.use_claude_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            opt_frame,
            text="Claude AI 정규화 사용  ·  카카오에서 못 찾으면 AI가 검색어를 보정해 재검색",
            variable=self.use_claude_var,
        ).pack(anchor="w")

        # ── ③ 입력 (파일 / 직접) ──
        input_frame = ttk.LabelFrame(main, text="  ③  주소 입력  ", padding=8,
                                     style="Section.TLabelframe")
        input_frame.pack(fill="both", expand=True, pady=(0, 10))

        self.notebook = ttk.Notebook(input_frame)
        self.notebook.pack(fill="both", expand=True)
        self._build_file_tab()
        self._build_text_tab()

        # ── 진행률 (공용) ──
        prog_frame = ttk.Frame(main)
        prog_frame.pack(fill="x", pady=(0, 6))

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(
            prog_frame, variable=self.progress_var, maximum=100
        )
        self.progress_bar.pack(fill="x")

        self.progress_label = ttk.Label(prog_frame, text="대기 중", style="Hint.TLabel")
        self.progress_label.pack(anchor="w", pady=(4, 0))

        # ── 로그 (공용) ──
        log_frame = ttk.LabelFrame(main, text="  처리 로그  ", padding=6,
                                   style="Section.TLabelframe")
        log_frame.pack(fill="both", expand=True)

        self.log_text = tk.Text(
            log_frame, height=8, wrap="word", font=self.font_mono, state="disabled"
        )
        scrollbar = ttk.Scrollbar(log_frame, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.log_text.pack(fill="both", expand=True)

    def _build_file_tab(self):
        """Build the file input tab."""
        file_tab = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(file_tab, text="   📄  파일 입력   ")
        file_tab.columnconfigure(1, weight=1)

        # Input file
        ttk.Label(file_tab, text="입력 파일").grid(
            row=0, column=0, sticky="w", pady=4, padx=(0, 8)
        )
        self.input_path_var = tk.StringVar()
        ttk.Entry(file_tab, textvariable=self.input_path_var).grid(
            row=0, column=1, padx=(0, 6), pady=4, sticky="ew"
        )
        ttk.Button(file_tab, text="찾아보기", command=self._browse_input).grid(
            row=0, column=2, pady=4
        )

        # Column selector
        ttk.Label(file_tab, text="주소 컬럼").grid(
            row=1, column=0, sticky="w", pady=4, padx=(0, 8)
        )
        self.column_var = tk.StringVar()
        self.column_combo = ttk.Combobox(
            file_tab, textvariable=self.column_var, state="readonly"
        )
        self.column_combo.grid(row=1, column=1, padx=(0, 6), pady=4, sticky="ew")

        # Output file
        ttk.Label(file_tab, text="출력 파일").grid(
            row=2, column=0, sticky="w", pady=4, padx=(0, 8)
        )
        self.output_path_var = tk.StringVar()
        ttk.Entry(file_tab, textvariable=self.output_path_var).grid(
            row=2, column=1, padx=(0, 6), pady=4, sticky="ew"
        )
        ttk.Button(file_tab, text="찾아보기", command=self._browse_output).grid(
            row=2, column=2, pady=4
        )

        # Buttons
        btn_frame = ttk.Frame(file_tab)
        btn_frame.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(14, 0))

        self.start_btn = ttk.Button(
            btn_frame, text="🚀  지오코딩 시작", command=self._start_geocoding,
            style="Accent.TButton"
        )
        self.start_btn.pack(side="left", expand=True, fill="x", padx=(0, 5), ipady=3)

        self.stop_btn = ttk.Button(
            btn_frame, text="■ 중지", command=self._stop_geocoding, state="disabled"
        )
        self.stop_btn.pack(side="left", expand=True, fill="x", padx=(5, 5), ipady=3)

        self.open_btn = ttk.Button(
            btn_frame, text="📂 출력 파일 열기", command=self._open_output, state="disabled"
        )
        self.open_btn.pack(side="left", expand=True, fill="x", padx=(5, 0), ipady=3)

    def _build_text_tab(self):
        """Build the direct text input tab."""
        text_tab = ttk.Frame(self.notebook, padding=14)
        self.notebook.add(text_tab, text="   ⌨  직접 입력   ")
        text_tab.columnconfigure(0, weight=1)
        text_tab.rowconfigure(3, weight=1)

        # Instructions
        ttk.Label(
            text_tab,
            text="주소를 한 줄에 하나씩 입력하세요  (예: 평촌고등학교 / 동안 경찰서 / 강남역 스타벅스)",
            style="Hint.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        # Text input area
        text_input_frame = ttk.Frame(text_tab)
        text_input_frame.grid(row=1, column=0, sticky="nsew", pady=(0, 6))

        self.text_input = tk.Text(
            text_input_frame, height=4, wrap="word", font=(UI_FONT_FAMILY, 10)
        )
        text_scroll = ttk.Scrollbar(text_input_frame, command=self.text_input.yview)
        self.text_input.configure(yscrollcommand=text_scroll.set)
        self.text_input.pack(side="left", fill="both", expand=True)
        text_scroll.pack(side="right", fill="y")

        # Buttons
        text_btn_frame = ttk.Frame(text_tab)
        text_btn_frame.grid(row=2, column=0, sticky="ew", pady=(0, 6))

        self.text_start_btn = ttk.Button(
            text_btn_frame, text="🚀  지오코딩 시작", command=self._start_text_geocoding,
            style="Accent.TButton"
        )
        self.text_start_btn.pack(side="left", expand=True, fill="x", padx=(0, 5), ipady=3)

        self.text_stop_btn = ttk.Button(
            text_btn_frame, text="■ 중지", command=self._stop_geocoding, state="disabled"
        )
        self.text_stop_btn.pack(side="left", expand=True, fill="x", padx=(5, 5), ipady=3)

        self.text_copy_btn = ttk.Menubutton(
            text_btn_frame, text="📋 결과 복사 ▾", state="disabled"
        )
        self.text_copy_btn.pack(side="left", expand=True, fill="x", padx=(5, 0))

        copy_menu = tk.Menu(self.text_copy_btn, tearoff=False)
        copy_menu.add_command(
            label="전체 복사 (셀)",
            command=lambda: self._copy_columns([0, 1, 2, 3, 4, 5],
                ["입력 주소", "위도", "경도", "매칭된 장소명", "매칭된 주소", "상태"]),
        )
        copy_menu.add_command(
            label="위도, 경도만 (셀)",
            command=lambda: self._copy_columns([1, 2], ["위도", "경도"]),
        )
        copy_menu.add_command(
            label="주소 + 좌표 (셀)",
            command=lambda: self._copy_columns([0, 1, 2],
                ["입력 주소", "위도", "경도"]),
        )
        copy_menu.add_command(
            label="매칭 장소명만 (셀)",
            command=lambda: self._copy_columns([3], ["매칭된 장소명"]),
        )
        copy_menu.add_separator()
        copy_menu.add_command(
            label="위도, 경도 (텍스트)",
            command=lambda: self._copy_columns([1, 2], fmt="text_comma"),
        )
        copy_menu.add_command(
            label="주소 → 좌표 (텍스트)",
            command=lambda: self._copy_columns([0, 1, 2], fmt="text_colon"),
        )
        self.text_copy_btn["menu"] = copy_menu

        # Results treeview
        result_frame = ttk.LabelFrame(text_tab, text="  결과  ", padding=6)
        result_frame.grid(row=3, column=0, sticky="nsew")

        columns = ("address", "lat", "lng", "place", "matched_addr", "status")
        self.result_tree = ttk.Treeview(
            result_frame, columns=columns, show="headings", height=6
        )
        self.result_tree.heading("address", text="입력 주소")
        self.result_tree.heading("lat", text="위도")
        self.result_tree.heading("lng", text="경도")
        self.result_tree.heading("place", text="매칭된 장소명")
        self.result_tree.heading("matched_addr", text="매칭된 주소")
        self.result_tree.heading("status", text="상태")

        self.result_tree.column("address", width=130, minwidth=80)
        self.result_tree.column("lat", width=90, minwidth=60, anchor="center")
        self.result_tree.column("lng", width=90, minwidth=60, anchor="center")
        self.result_tree.column("place", width=150, minwidth=80)
        self.result_tree.column("matched_addr", width=200, minwidth=100)
        self.result_tree.column("status", width=90, minwidth=60, anchor="center")

        tree_scroll_y = ttk.Scrollbar(
            result_frame, orient="vertical", command=self.result_tree.yview
        )
        tree_scroll_x = ttk.Scrollbar(
            result_frame, orient="horizontal", command=self.result_tree.xview
        )
        self.result_tree.configure(
            yscrollcommand=tree_scroll_y.set, xscrollcommand=tree_scroll_x.set
        )
        tree_scroll_y.pack(side="right", fill="y")
        tree_scroll_x.pack(side="bottom", fill="x")
        self.result_tree.pack(fill="both", expand=True)

    # ── Shared helpers ──

    def _load_saved_keys(self):
        keys = load_saved_keys()
        if keys.get("kakao_rest_api_key"):
            self.kakao_key_var.set(keys["kakao_rest_api_key"])
        if keys.get("anthropic_api_key"):
            self.anthropic_key_var.set(keys["anthropic_api_key"])

    def _log(self, message: str):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _validate_api_keys(self) -> bool:
        """Validate that required API keys are provided."""
        if not self.kakao_key_var.get().strip():
            messagebox.showerror("오류", "카카오 REST API Key를 입력하세요.")
            return False
        if self.use_claude_var.get() and not self.anthropic_key_var.get().strip():
            messagebox.showerror("오류", "Anthropic API Key를 입력하세요.\n(Claude 비활성화 시 불필요)")
            return False
        return True

    def _stop_geocoding(self):
        self.stop_requested = True
        self._log("중지 요청됨... 현재 작업 완료 후 중단합니다.")

    def _progress_callback(self, current: int, total: int, address: str, status_msg: str):
        pct = (current / total) * 100
        self.root.after(0, self._update_progress, pct, current, total, address, status_msg)

    def _update_progress(self, pct, current, total, address, status_msg):
        self.progress_var.set(pct)
        self.progress_label.configure(text=f"{current}/{total}  ({pct:.0f}%)")
        self._log(f"[{current}/{total}] {address}  →  {status_msg}")

    def _set_running(self, running: bool, mode: str = "file"):
        """Enable/disable UI elements based on running state."""
        self.is_running = running
        if running:
            self.start_btn.configure(state="disabled")
            self.text_start_btn.configure(state="disabled")
            if mode == "file":
                self.stop_btn.configure(state="normal")
                self.open_btn.configure(state="disabled")
            else:
                self.text_stop_btn.configure(state="normal")
        else:
            self.start_btn.configure(state="normal")
            self.text_start_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            self.text_stop_btn.configure(state="disabled")
            self.stop_requested = False

    # ── File mode ──

    def _browse_input(self):
        path = filedialog.askopenfilename(
            title="입력 파일 선택",
            filetypes=[
                ("Excel/CSV 파일", "*.xlsx *.csv"),
                ("Excel 파일", "*.xlsx"),
                ("CSV 파일", "*.csv"),
                ("모든 파일", "*.*"),
            ],
        )
        if path:
            self.input_path_var.set(path)
            self._load_columns(path)
            p = Path(path)
            self.output_path_var.set(str(p.parent / f"{p.stem}_geocoded{p.suffix}"))

    def _load_columns(self, path: str):
        try:
            ext = Path(path).suffix.lower()
            if ext == ".xlsx":
                df = pd.read_excel(path, engine="openpyxl", nrows=0)
            elif ext == ".csv":
                try:
                    df = pd.read_csv(path, encoding="utf-8", nrows=0)
                except UnicodeDecodeError:
                    df = pd.read_csv(path, encoding="cp949", nrows=0)
            else:
                return
            self.columns = df.columns.tolist()
            self.column_combo["values"] = self.columns
            if self.columns:
                self.column_combo.current(0)
            self._log(f"파일 로드 완료: 컬럼 {len(self.columns)}개 발견 → {self.columns}")
        except Exception as e:
            self._log(f"파일 읽기 실패: {e}")

    def _browse_output(self):
        path = filedialog.asksaveasfilename(
            title="출력 파일 저장 위치",
            defaultextension=".xlsx",
            filetypes=[
                ("Excel 파일", "*.xlsx"),
                ("CSV 파일", "*.csv"),
            ],
        )
        if path:
            self.output_path_var.set(path)

    def _open_output(self):
        path = self.output_path_var.get().strip()
        if not path or not Path(path).exists():
            messagebox.showwarning("알림", "출력 파일이 아직 없습니다.")
            return
        os.startfile(path)

    def _validate(self) -> bool:
        if not self._validate_api_keys():
            return False
        if not self.input_path_var.get().strip():
            messagebox.showerror("오류", "입력 파일을 선택하세요.")
            return False
        if not self.column_var.get():
            messagebox.showerror("오류", "주소 컬럼을 선택하세요.")
            return False
        if not self.output_path_var.get().strip():
            messagebox.showerror("오류", "출력 파일 경로를 지정하세요.")
            return False
        return True

    def _start_geocoding(self):
        if not self._validate():
            return

        self._set_running(True, "file")
        self.progress_var.set(0)
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

        if self.save_keys_var.get():
            save_keys(self.kakao_key_var.get().strip(), self.anthropic_key_var.get().strip())

        thread = threading.Thread(target=self._run_geocoding, daemon=True)
        thread.start()

    def _run_geocoding(self):
        try:
            kakao_key = self.kakao_key_var.get().strip()
            anthropic_key = self.anthropic_key_var.get().strip()
            input_path = self.input_path_var.get().strip()
            column = self.column_var.get()
            output_path = self.output_path_var.get().strip()
            use_claude = self.use_claude_var.get()

            config = AppConfig(
                kakao_api_key=kakao_key,
                anthropic_api_key=anthropic_key or "unused",
            )

            self.root.after(0, self._log, f"입력 파일 읽는 중: {input_path}")
            df, records = read_input(input_path, column)
            self.root.after(0, self._log, f"지오코딩할 주소 {len(records)}개를 찾았습니다.\n")

            if not records:
                self.root.after(0, self._log, "처리할 주소가 없습니다.")
                self.root.after(0, self._finish_file)
                return

            kakao = KakaoLocalClient(
                api_key=config.kakao_api_key,
                rps_limit=config.kakao_requests_per_second,
            )
            claude = ClaudeNormalizer(
                api_key=config.anthropic_api_key,
                model=config.claude_model,
            )

            pipeline = GeocodePipeline(
                kakao_client=kakao,
                claude_normalizer=claude,
                use_claude_fallback=use_claude,
            )

            pipeline.geocode_batch(
                records,
                progress_callback=self._progress_callback,
                stop_flag=lambda: self.stop_requested,
            )

            write_output(df, records, output_path)

            stats = pipeline.stats
            total = sum(stats.values())
            summary = (
                f"\n{'='*40}\n"
                f"  지오코딩 완료!\n"
                f"{'='*40}\n"
                f"  총 처리:              {total}\n"
                f"  카카오 직접 매칭:      {stats['direct']}\n"
                f"  Claude 보정 후 매칭:   {stats['normalized']}\n"
                f"  미발견:               {stats['not_found']}\n"
                f"  오류:                 {stats['errors']}\n"
                f"{'='*40}\n"
                f"  결과 저장: {output_path}\n"
            )
            self.root.after(0, self._log, summary)
            self.root.after(
                0,
                lambda: messagebox.showinfo(
                    "완료",
                    f"지오코딩 완료!\n\n"
                    f"총 {total}건 처리\n"
                    f"  성공: {stats['direct'] + stats['normalized']}건\n"
                    f"  미발견: {stats['not_found']}건\n\n"
                    f"결과 파일: {output_path}",
                ),
            )

        except Exception as e:
            self.root.after(0, self._log, f"\n오류 발생: {e}")
            self.root.after(0, lambda: messagebox.showerror("오류", str(e)))

        finally:
            self.root.after(0, self._finish_file)

    def _finish_file(self):
        self._set_running(False)
        output = self.output_path_var.get().strip()
        if output and Path(output).exists():
            self.open_btn.configure(state="normal")

    # ── Text mode ──

    def _start_text_geocoding(self):
        """Start geocoding from direct text input."""
        if not self._validate_api_keys():
            return

        text = self.text_input.get("1.0", "end").strip()
        if not text:
            messagebox.showerror("오류", "주소를 입력하세요.")
            return

        addresses = [line.strip() for line in text.splitlines() if line.strip()]
        if not addresses:
            messagebox.showerror("오류", "유효한 주소가 없습니다.")
            return

        self._set_running(True, "text")
        self.text_copy_btn.configure(state="disabled")
        self.progress_var.set(0)
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

        # Clear previous results
        for item in self.result_tree.get_children():
            self.result_tree.delete(item)

        if self.save_keys_var.get():
            save_keys(self.kakao_key_var.get().strip(), self.anthropic_key_var.get().strip())

        thread = threading.Thread(
            target=self._run_text_geocoding, args=(addresses,), daemon=True
        )
        thread.start()

    def _run_text_geocoding(self, addresses: list):
        """Run geocoding on directly entered text addresses."""
        try:
            kakao_key = self.kakao_key_var.get().strip()
            anthropic_key = self.anthropic_key_var.get().strip()
            use_claude = self.use_claude_var.get()

            config = AppConfig(
                kakao_api_key=kakao_key,
                anthropic_api_key=anthropic_key or "unused",
            )

            self.root.after(
                0, self._log, f"직접 입력 지오코딩 시작: {len(addresses)}개 주소\n"
            )

            records = [
                AddressRecord(row_index=i, original_address=addr)
                for i, addr in enumerate(addresses)
            ]

            kakao = KakaoLocalClient(
                api_key=config.kakao_api_key,
                rps_limit=config.kakao_requests_per_second,
            )
            claude = ClaudeNormalizer(
                api_key=config.anthropic_api_key,
                model=config.claude_model,
            )

            pipeline = GeocodePipeline(
                kakao_client=kakao,
                claude_normalizer=claude,
                use_claude_fallback=use_claude,
            )

            pipeline.geocode_batch(
                records,
                progress_callback=self._progress_callback,
                stop_flag=lambda: self.stop_requested,
            )

            # Display results in treeview
            status_map = {
                GeoStatus.SUCCESS_DIRECT: ("카카오 매칭", "ok"),
                GeoStatus.SUCCESS_NORMALIZED: ("Claude 보정", "norm"),
                GeoStatus.NOT_FOUND: ("미발견", "none"),
                GeoStatus.ERROR: ("오류", "err"),
            }
            for i, record in enumerate(records):
                r = record.result
                if r:
                    label, color_tag = status_map.get(r.status, ("", "none"))
                    values = (
                        record.original_address,
                        f"{r.latitude:.6f}" if r.latitude is not None else "",
                        f"{r.longitude:.6f}" if r.longitude is not None else "",
                        r.matched_place_name or "",
                        r.matched_address or "",
                        label,
                    )
                    tags = (color_tag,) + (("odd",) if i % 2 else ())
                    self.root.after(
                        0,
                        lambda v=values, t=tags: self.result_tree.insert(
                            "", "end", values=v, tags=t
                        ),
                    )

            stats = pipeline.stats
            total = sum(stats.values())
            summary = (
                f"\n{'='*40}\n"
                f"  지오코딩 완료!\n"
                f"{'='*40}\n"
                f"  총 처리:              {total}\n"
                f"  카카오 직접 매칭:      {stats['direct']}\n"
                f"  Claude 보정 후 매칭:   {stats['normalized']}\n"
                f"  미발견:               {stats['not_found']}\n"
                f"  오류:                 {stats['errors']}\n"
                f"{'='*40}\n"
            )
            self.root.after(0, self._log, summary)

        except Exception as e:
            self.root.after(0, self._log, f"\n오류 발생: {e}")
            self.root.after(0, lambda: messagebox.showerror("오류", str(e)))

        finally:
            self.root.after(0, self._finish_text)

    def _finish_text(self):
        """Reset UI state after text geocoding completes."""
        self._set_running(False)
        if self.result_tree.get_children():
            self.text_copy_btn.configure(state="normal")

    def _copy_columns(self, col_indices, header_names=None, fmt="cell"):
        """Copy selected columns from results to clipboard.

        Args:
            col_indices: list of treeview value indices to copy.
            header_names: column headers (used only when fmt="cell").
            fmt: "cell" (tab-separated), "text_comma" (comma-separated values),
                 or "text_colon" (address: lat, lng).
        """
        items = self.result_tree.get_children()
        if not items:
            return

        lines = []

        if fmt == "cell":
            if header_names:
                lines.append("\t".join(header_names))
            for item in items:
                values = self.result_tree.item(item, "values")
                lines.append("\t".join(str(values[i]) for i in col_indices))

        elif fmt == "text_comma":
            for item in items:
                values = self.result_tree.item(item, "values")
                lines.append(", ".join(str(values[i]) for i in col_indices))

        elif fmt == "text_colon":
            for item in items:
                values = self.result_tree.item(item, "values")
                addr = str(values[col_indices[0]])
                rest = ", ".join(str(values[i]) for i in col_indices[1:])
                lines.append(f"{addr}: {rest}")

        text = "\n".join(lines)
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

        row_count = len(lines) if fmt != "cell" else len(lines) - (1 if header_names else 0)
        messagebox.showinfo(
            "복사 완료",
            f"결과 {row_count}건이 클립보드에 복사되었습니다.",
        )

    def run(self):
        self.root.mainloop()
