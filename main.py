import sys
import tkinter as tk
from tkinter import messagebox, ttk
import pyperclip
import json
import os
import time
import subprocess

# --- ПРОВЕРКА НА ЗАПУЩЕННЫЙ ЭКЗЕМПЛЯР ---
LOCK_FILE = "/tmp/codnito_cellarium.lock"

def is_already_running():
    """Проверяет, запущен ли уже CodnitoCellarium."""
    if os.path.exists(LOCK_FILE):
        try:
            with open(LOCK_FILE, "r") as f:
                pid = int(f.read().strip())
            os.kill(pid, 0)
            return pid
        except (OSError, ValueError):
            return None
    return None

def toggle_existing_window():
    """Переключает окно: если активно — сворачивает, если нет — активирует."""
    try:
        # 1. Ищем окно CodnitoCellarium через wmctrl -l
        result = subprocess.run(
            ['wmctrl', '-l'],
            capture_output=True, text=True, timeout=2
        )
        
        win_id = None
        for line in result.stdout.strip().split('\n'):
            if 'CodnitoCellarium' in line:
                win_id = line.split()[0]  # например, "0x02800038"
                break
        
        if not win_id:
            return False
        
        # 2. Преобразуем hex-ID в десятичное число
        win_id_dec = int(win_id, 16)
        
        # 3. Получаем ID активного окна (десятичное)
        active_id = subprocess.run(
            ['xdotool', 'getactivewindow'],
            capture_output=True, text=True, timeout=2
        ).stdout.strip()
        
        # 4. Если окно уже активно — сворачиваем, иначе — активируем
        if active_id == str(win_id_dec):
            subprocess.run(['xdotool', 'windowminimize', str(win_id_dec)], check=True, timeout=2)
        else:
            subprocess.run(['wmctrl', '-i', '-a', win_id], check=True, timeout=2)
        
        return True
    except Exception as e:
        print(f"Ошибка переключения окна: {e}")
    return False

# --- НАСТРОЙКИ (по умолчанию) ---
DEFAULT_MAX_RECORDS = 200
DEFAULT_MAX_PINNED = 20
FILE_NAME = "codnito_cellarium_history.json"
SETTINGS_FILE = "codnito_cellarium_settings.json"
APP_NAME = "CodnitoCellarium"

# --- ЦВЕТА ---
BG_COLOR = "#000000"          
FG_COLOR = "#8ab4f8"          
SELECT_BG = "#1e3a5f"         
SELECT_FG = "#00ff00"         
BTN_BG = "#111111"            
BTN_FG = "#8ab4f8"            
SCROLL_BG = "#111111"         
SCROLL_TROUGH = "#000000"     
ENTRY_BG = "#111111"

# --- ГЛОБАЛЬНЫЕ ПЕРЕМЕННЫЕ ---
history = []
last_clipboard = ""
ignore_until = 0
max_records = DEFAULT_MAX_RECORDS
max_pinned = DEFAULT_MAX_PINNED
click_timer = None

# --- ЗАГРУЗКА НАСТРОЕК ---
def load_settings():
    global max_records, max_pinned
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                max_records = data.get("max_records", DEFAULT_MAX_RECORDS)
                max_pinned = data.get("max_pinned", DEFAULT_MAX_PINNED)
        except:
            pass

def save_settings():
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump({"max_records": max_records, "max_pinned": max_pinned}, f, indent=2)

# --- ЗАГРУЗКА И СОХРАНЕНИЕ ИСТОРИИ ---
def load_history():
    if os.path.exists(FILE_NAME):
        try:
            with open(FILE_NAME, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return []
    return []

def save_history(history):
    with open(FILE_NAME, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

# --- ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ ---
def get_ordered_history():
    pinned = [item for item in history if item.get("pinned")]
    normal = [item for item in history if not item.get("pinned")]
    return pinned + normal

def trim_history():
    """Удаляет самые старые обычные записи, если их больше max_records."""
    pinned_count = sum(1 for item in history if item.get("pinned"))
    normal_count = len(history) - pinned_count
    if normal_count > max_records:
        for i in range(len(history) - 1, -1, -1):
            if not history[i].get("pinned"):
                del history[i]
                break

# --- ОБНОВЛЕНИЕ СЧЁТЧИКА ---
def update_counter():
    pinned_count = sum(1 for item in history if item.get("pinned"))
    normal_count = len(history) - pinned_count
    counter_label.config(text=f"Скопировано: {normal_count} / {max_records}   |   Закреплено: {pinned_count} / {max_pinned}")

# --- ЛОГИКА ---
def update_listbox():
    listbox.delete(0, tk.END)
    ordered = get_ordered_history()
    
    for i, item in enumerate(ordered):
        prefix = "📌 " if item.get("pinned") else ""
        display_text = item["text"].replace("\n", " ")[:100] 
        if len(item["text"]) > 100:
            display_text += "..."
        listbox.insert(tk.END, f"{prefix}{display_text}")
        
        if i < len(ordered) - 1:
            listbox.insert(tk.END, "")
    
    update_counter()

def add_to_history(text):
    global last_clipboard
    if not text or not text.strip():
        return
    if text == last_clipboard:
        return
    for item in history:
        if item["text"] == text:
            return

    history.insert(0, {"text": text, "pinned": False})
    trim_history()
    save_history(history)
    update_listbox()
    last_clipboard = text

def check_clipboard():
    global ignore_until
    current_time = time.time()
    
    if current_time < ignore_until:
        root.after(1000, check_clipboard)
        return

    try:
        text = pyperclip.paste()
        if text and text != last_clipboard:
            add_to_history(text)
    except:
        pass
    root.after(1000, check_clipboard)

def on_left_click(event):
    """Одинарный клик левой: закрывает панель (с задержкой) и возвращает фокус списку"""
    global click_timer
    listbox.focus_set()
    if click_timer is not None:
        root.after_cancel(click_timer)
    click_timer = root.after(250, hide_preview)

def on_left_double_click(event):
    """Двойной клик левой: открывает панель"""
    global click_timer
    if click_timer is not None:
        root.after_cancel(click_timer)
        click_timer = None
    
    selection = listbox.curselection()
    if not selection:
        return
    idx = selection[0]
    if idx % 2 != 0: 
        return
    real_index = idx // 2
    ordered = get_ordered_history()
    
    if real_index < len(ordered):
        full_text = ordered[real_index]["text"]
        show_preview(full_text)

def on_right_click(event):
    """Клик правой: копирует текст в буфер"""
    global ignore_until, last_clipboard
    selection = listbox.curselection()
    if not selection:
        return
    idx = selection[0]
    if idx % 2 != 0: 
        return
    real_index = idx // 2
    ordered = get_ordered_history()
    
    if real_index < len(ordered):
        text = ordered[real_index]["text"]
        ignore_until = time.time() + 1.5
        pyperclip.copy(text)
        last_clipboard = text

def paste_with_alt_tab():
    """Активирует предыдущее окно из стека X11 и вставляет Ctrl+V"""
    try:
        output = subprocess.check_output(
            ['xprop', '-root', '_NET_CLIENT_LIST_STACKING'], timeout=2
        ).decode()
        
        window_ids = [w.strip() for w in output.split('#')[1].split(',')]
        
        if len(window_ids) >= 2:
            prev_win_id = window_ids[-2]
            subprocess.run(['xdotool', 'windowactivate', '--sync', prev_win_id], 
                           check=True, timeout=2)
            time.sleep(0.15)
            subprocess.run(['xdotool', 'key', '--clearmodifiers', 'ctrl+v'], 
                           check=True, timeout=2)
    except Exception as e:
        print(f"Ошибка вставки: {e}")

def on_enter_key(event=None):
    """Enter на выбранном сообщении: копирует в буфер и вставляет в предыдущее окно"""
    global ignore_until, last_clipboard
    
    # Не перехватываем Enter, если открыто окно редактирования или настроек
    for child in root.winfo_children():
        if isinstance(child, tk.Toplevel):
            return "break"

    selection = listbox.curselection()
    if not selection:
        return "break"
    idx = selection[0]
    if idx % 2 != 0: 
        return "break"
    real_index = idx // 2
    ordered = get_ordered_history()
    
    if real_index < len(ordered):
        text = ordered[real_index]["text"]
        ignore_until = time.time() + 1.5
        pyperclip.copy(text)
        last_clipboard = text
        
        root.after(50, paste_with_alt_tab)
        
    return "break"

def on_ctrl_c_in_listbox(event):
    """Блокируем Ctrl+C в списке, чтобы не было лагов"""
    messagebox.showinfo("Внимание", "Чтобы скопировать текст, кликните правой кнопкой мыши по сообщению или нажмите Enter.")
    return "break"

def show_preview(text):
    if not paned_window.winfo_ismapped():
        pass
    text_preview.config(state=tk.NORMAL)
    text_preview.delete("1.0", tk.END)
    text_preview.insert(tk.END, text)
    text_preview.config(state=tk.DISABLED)
    paned_window.paneconfigure(right_frame, minsize=250, width=300)
    paned_window.add(right_frame, minsize=250)

def hide_preview():
    if paned_window.winfo_ismapped():
        try:
            paned_window.forget(right_frame)
        except:
            pass

def copy_from_preview():
    global ignore_until
    try:
        selected_text = text_preview.get(tk.SEL_FIRST, tk.SEL_LAST)
        if selected_text.strip():
            ignore_until = time.time() + 1.5
            pyperclip.copy(selected_text)
            add_to_history(selected_text)
            messagebox.showinfo("Успех", "Фрагмент скопирован и добавлен в историю!")
            text_preview.tag_remove(tk.SEL, "1.0", tk.END)
    except tk.TclError:
        messagebox.showwarning("Внимание", "Выделите текст в правой панели.")

def on_ctrl_c_in_preview(event):
    global ignore_until
    try:
        selected_text = text_preview.get(tk.SEL_FIRST, tk.SEL_LAST)
        if selected_text.strip():
            ignore_until = time.time() + 1.5
            pyperclip.copy(selected_text)
            text_preview.tag_remove(tk.SEL, "1.0", tk.END)
    except tk.TclError:
        pass
    return "break"

def on_pin_selected():
    selection = listbox.curselection()
    if not selection:
        return
    real_indices = [i // 2 for i in selection if i % 2 == 0]
    ordered = get_ordered_history()
    
    pinned_count = sum(1 for i in history if i.get("pinned"))
    to_pin_count = 0
    for idx in real_indices:
        if idx < len(ordered) and not ordered[idx].get("pinned"):
            to_pin_count += 1
            
    if pinned_count + to_pin_count > max_pinned:
        messagebox.showwarning("Лимит", f"Нельзя закрепить больше {max_pinned} записей!")
        return
    
    for idx in real_indices:
        if idx < len(ordered):
            item = ordered[idx]
            item["pinned"] = not item.get("pinned", False)
    
    save_history(history)
    update_listbox()

# --- УДАЛЕНИЕ ---
def clear_all_history():
    if not history:
        messagebox.showinfo("Информация", "История уже пуста.")
        return
    if messagebox.askyesno("Подтверждение", "Вы уверены, что хотите удалить ВСЮ историю?"):
        history.clear()
        save_history(history)
        update_listbox()
        text_preview.config(state=tk.NORMAL)
        text_preview.delete("1.0", tk.END)
        text_preview.config(state=tk.DISABLED)

def delete_selected():
    selection = listbox.curselection()
    if not selection:
        messagebox.showwarning("Внимание", "Выберите сообщения для удаления.")
        return
    
    real_indices = [i // 2 for i in selection if i % 2 == 0]
    ordered = get_ordered_history()
    
    to_delete = []
    for idx in real_indices:
        if idx < len(ordered):
            item = ordered[idx]
            for h in history:
                if h["text"] == item["text"]:
                    to_delete.append(h)
                    break
    
    if not to_delete:
        return
        
    if messagebox.askyesno("Подтверждение", f"Удалить {len(to_delete)} выбранных сообщений?"):
        for item in to_delete:
            if item in history:
                history.remove(item)
        save_history(history)
        update_listbox()

# --- ОКНО РЕДАКТИРОВАНИЯ ---
def open_edit_window():
    selection = listbox.curselection()
    if not selection:
        messagebox.showwarning("Внимание", "Выберите сообщение для редактирования.")
        return
    idx = selection[0]
    if idx % 2 != 0:
        return
    real_index = idx // 2
    ordered = get_ordered_history()
    
    if real_index >= len(ordered):
        return
    
    item = ordered[real_index]
    current_text = item["text"]
    
    real_item = None
    for h in history:
        if h["text"] == current_text:
            real_item = h
            break
    
    if not real_item:
        return
    
    edit_win = tk.Toplevel(root)
    edit_win.title("Редактирование сообщения")
    edit_win.geometry("600x400")
    edit_win.configure(bg=BG_COLOR)
    edit_win.transient(root)
    edit_win.grab_set()
    
    text_edit = tk.Text(edit_win, wrap=tk.WORD, bg="#111111", fg=FG_COLOR, 
                        font=("Consolas", 11), insertbackground=FG_COLOR, padx=10, pady=10)
    text_edit.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
    text_edit.insert("1.0", current_text)
    
    text_edit.bind("<Control-a>", lambda e: (text_edit.tag_add(tk.SEL, "1.0", tk.END), "break")[1])
    
    def save_edit():
        global ignore_until
        new_text = text_edit.get("1.0", tk.END).strip()
        if new_text and new_text != current_text:
            ignore_until = time.time() + 1.5
            real_item["text"] = new_text
            save_history(history)
            update_listbox()
    
    def on_close():
        save_edit()
        edit_win.destroy()
    
    edit_win.protocol("WM_DELETE_WINDOW", on_close)
    
    btn_save = ttk.Button(edit_win, text="Сохранить", command=on_close)
    btn_save.pack(pady=5)
    
    edit_win.bind("<Escape>", lambda e: on_close())

# --- ОКНО НАСТРОЕК ---
def open_settings_window():
    settings_win = tk.Toplevel(root)
    settings_win.title("Настройки")
    settings_win.geometry("350x250") 
    settings_win.configure(bg=BG_COLOR)
    settings_win.transient(root)
    settings_win.grab_set()
    
    lbl1 = tk.Label(settings_win, text="Макс. обычных сообщений:", bg=BG_COLOR, fg=FG_COLOR)
    lbl1.pack(pady=(15, 5))
    entry_max_records = tk.Entry(settings_win, bg=ENTRY_BG, fg=FG_COLOR, insertbackground=FG_COLOR)
    entry_max_records.pack()
    entry_max_records.insert(0, str(max_records))
    
    lbl2 = tk.Label(settings_win, text="Макс. закреплённых:", bg=BG_COLOR, fg=FG_COLOR)
    lbl2.pack(pady=(10, 5))
    entry_max_pinned = tk.Entry(settings_win, bg=ENTRY_BG, fg=FG_COLOR, insertbackground=FG_COLOR)
    entry_max_pinned.pack()
    entry_max_pinned.insert(0, str(max_pinned))
    
    warn_label = tk.Label(settings_win, 
                          text="⚠️ Не ставьте слишком много!\nПри большом количестве сообщений возможны лаги.", 
                          bg=BG_COLOR, fg="#ff5555", font=("Arial", 9, "italic"))
    warn_label.pack(pady=10)
    
    def save_settings_window():
        global max_records, max_pinned
        try:
            new_records = int(entry_max_records.get())
            new_pinned = int(entry_max_pinned.get())
            if new_records < 1 or new_pinned < 1:
                raise ValueError
            max_records = new_records
            max_pinned = new_pinned
            save_settings()
            update_counter()
            messagebox.showinfo("Успех", "Настройки сохранены!")
            settings_win.destroy()
        except:
            messagebox.showerror("Ошибка", "Введите положительные числа.")
    
    btn_save_settings = ttk.Button(settings_win, text="Сохранить", command=save_settings_window)
    btn_save_settings.pack(pady=5)

# Проверяем, запущен ли уже экземпляр
existing_pid = is_already_running()
if existing_pid:
    if toggle_existing_window():
        print("CodnitoCellarium: окно переключено.")
        sys.exit(0)
    else:
        print("CodnitoCellarium уже запущен, но окно не найдено.")
        sys.exit(0)

# Записываем PID в lock-файл
with open(LOCK_FILE, "w") as f:
    f.write(str(os.getpid()))

# --- ИНТЕРФЕЙС ---
root = tk.Tk()
root.title(APP_NAME)
root.geometry("850x650") 
root.configure(bg=BG_COLOR)

# --- УСТАНОВКА ИКОНКИ ОКНА ---
try:
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'c_cel.png')
    icon = tk.PhotoImage(file=icon_path)
    root.iconphoto(True, icon)
except Exception as e:
    print(f"Не удалось загрузить иконку: {e}")

load_settings()
history = load_history()

style = ttk.Style()
style.theme_use('clam')
style.configure("TFrame", background=BG_COLOR)
style.configure("TLabel", background=BG_COLOR, foreground=FG_COLOR)
style.configure("TButton",
                background=BTN_BG,
                foreground=BTN_FG,
                borderwidth=1,
                relief="solid",
                bordercolor="#333333",
                padding=5)
style.map("TButton", 
          background=[('active', '#222222')],
          bordercolor=[('active', '#555555')],
          foreground=[('active', '#ffffff')])

style.configure("TScrollbar",
                background=SCROLL_BG,
                troughcolor=SCROLL_TROUGH,
                borderwidth=0,
                arrowsize=0)
style.map("TScrollbar", background=[('active', '#333333')])

frame_top = ttk.Frame(root)
frame_top.pack(pady=5, fill=tk.X)

btn_pin = ttk.Button(frame_top, text="Закрепить/Открепить", command=on_pin_selected)
btn_pin.pack(side=tk.LEFT, padx=3)

btn_edit = ttk.Button(frame_top, text="Редактировать", command=open_edit_window)
btn_edit.pack(side=tk.LEFT, padx=3)

btn_delete = ttk.Button(frame_top, text="Удалить выбранные", command=delete_selected)
btn_delete.pack(side=tk.LEFT, padx=3)

btn_clear_all = ttk.Button(frame_top, text="Очистить всё", command=clear_all_history)
btn_clear_all.pack(side=tk.LEFT, padx=3)

btn_settings = ttk.Button(frame_top, text="Настройки", command=open_settings_window)
btn_settings.pack(side=tk.LEFT, padx=3)

counter_label = tk.Label(root, text="Скопировано: 0 / 200   |   Закреплено: 0 / 20", 
                         bg=BG_COLOR, fg=FG_COLOR, font=("Consolas", 10, "bold"))
counter_label.pack(pady=5)

paned_window = tk.PanedWindow(root, orient=tk.HORIZONTAL, bg=BG_COLOR, sashwidth=5, sashrelief="flat")
paned_window.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

left_frame = tk.Frame(paned_window, bg=BG_COLOR)
scrollbar = ttk.Scrollbar(left_frame)
scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

listbox = tk.Listbox(left_frame, yscrollcommand=scrollbar.set, 
                     font=("Consolas", 11),
                     bg=BG_COLOR, 
                     fg=FG_COLOR, 
                     selectbackground=SELECT_BG, 
                     selectforeground=SELECT_FG,
                     highlightthickness=0, 
                     bd=0,
                     activestyle='none',
                     selectmode=tk.EXTENDED)

listbox.pack(fill=tk.BOTH, expand=True)
scrollbar.config(command=listbox.yview)

paned_window.add(left_frame, minsize=250)

right_frame = tk.Frame(paned_window, bg=BG_COLOR)
text_preview = tk.Text(right_frame, wrap=tk.WORD, 
                       bg="#111111", fg=FG_COLOR, 
                       font=("Consolas", 11),
                       insertbackground=FG_COLOR,
                       state=tk.DISABLED,
                       padx=10, pady=10)
text_preview.pack(fill=tk.BOTH, expand=True)
btn_copy_fragment = ttk.Button(right_frame, text="Скопировать выделенное (в историю)", command=copy_from_preview)
btn_copy_fragment.pack(pady=5, fill=tk.X, padx=10)
text_preview.bind("<Control-c>", on_ctrl_c_in_preview)
text_preview.bind("<Control-a>", lambda e: (text_preview.tag_add(tk.SEL, "1.0", tk.END), "break")[1])

# Привязки событий
listbox.bind("<Button-1>", on_left_click)
listbox.bind("<Double-Button-1>", on_left_double_click)
listbox.bind("<Button-3>", on_right_click)
listbox.bind("<Return>", on_enter_key)
listbox.bind("<KP_Enter>", on_enter_key)
listbox.bind("<Control-c>", on_ctrl_c_in_listbox)

root.after(1000, check_clipboard)
update_listbox()

# --- АВТОВЫДЕЛЕНИЕ ПЕРВОГО СООБЩЕНИЯ И ФОКУС НА СПИСОК ---
def select_first_on_start():
    if listbox.size() > 0:
        listbox.selection_set(0)
        listbox.activate(0)
        listbox.see(0)
    listbox.focus_set()

select_first_on_start()

def on_window_map(event):
    if event.widget == root:
        listbox.focus_set()
        if listbox.size() > 0 and not listbox.curselection():
            listbox.selection_set(0)
            listbox.activate(0)

root.bind("<Map>", on_window_map)

def on_exit():
    try:
        os.remove(LOCK_FILE)
    except:
        pass
    root.destroy()

root.protocol("WM_DELETE_WINDOW", on_exit)

root.mainloop()