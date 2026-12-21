import customtkinter as ctk
import xml.etree.ElementTree as ET
from typing import Optional

# ============================================================
#  БАЗА ЗНАНИЙ — загрузка из XML
# ============================================================
class KnowledgeBase:
    def __init__(self, xml_path: str = "4.xml"):
        self.tree = ET.parse(xml_path)
        self.root = self.tree.getroot()
        self.facts = {}
        self.productions = []
        self._load()

    def _load(self):
        # Загрузка фактов
        for fact in self.root.find("facts").findall("fact"):
            self.facts[fact.get("id")] = {
                "name": fact.get("name"),
                "category": fact.get("category"),
                "price": fact.get("price"),
            }

        # Загрузка продукций
        for prod in self.root.find("productions").findall("production"):
            conditions = []
            cond_elem = prod.find("condition")
            and_elem = cond_elem.find("and")
            if and_elem is not None:
                for param in and_elem.findall("param"):
                    conditions.append({
                        "name": param.get("name"),
                        "value": param.get("value"),
                    })

            self.productions.append({
                "id": prod.get("id"),
                "name": prod.find("name").text,
                "sphere": prod.find("sphere").text,
                "conditions": conditions,
                "recommendation": prod.find("recommendation").text,
            })

    def get_facts(self):
        return self.facts

    def get_productions(self):
        return self.productions


# ============================================================
#  РЕШАТЕЛЬ (механизм вывода) — прямой вывод
# ============================================================
class InferenceEngine:
    def __init__(self, kb: KnowledgeBase):
        self.kb = kb
        self.user_answers: dict[str, str] = {}
        self.matched_productions: list[dict] = []

    def set_answer(self, param_name: str, value: str):
        self.user_answers[param_name] = value

    def get_answer(self, param_name: str) -> Optional[str]:
        return self.user_answers.get(param_name)

    def backward(self, param_name: str):
        """Удалить ответ — вернуться назад."""
        if param_name in self.user_answers:
            del self.user_answers[param_name]

    def evaluate(self) -> list[dict]:
        """Прямой вывод: проверить все продукции и вернуть подходящие."""
        self.matched_productions = []
        for prod in self.kb.get_productions():
            all_match = True
            for cond in prod["conditions"]:
                user_val = self.user_answers.get(cond["name"])
                if user_val is None or user_val != cond["value"]:
                    all_match = False
                    break
            if all_match:
                self.matched_productions.append(prod)
        return self.matched_productions

    def can_evaluate(self) -> bool:
        """Можно ли уже дать рекомендацию (хотя бы одна продукция сработала)?"""
        return len(self.evaluate()) > 0


# ============================================================
#  ВОПРОСЫ для диалога
# ============================================================
QUESTIONS = [
    {
        "param": "purpose",
        "text": "Для чего вам нужен письменный прибор?",
        "options": ["письмо", "рисование", "подпись", "заметки", "каллиграфия"],
    },
    {
        "param": "surface",
        "text": "На какой поверхности вы будете писать/рисовать?",
        "options": ["бумага", "белая доска", "ткань", "стекло"],
    },
    {
        "param": "user",
        "text": "Кто будет использовать прибор?",
        "options": ["студент", "школьник", "профессионал", "художник", "ребенок"],
    },
    {
        "param": "budget",
        "text": "Какой у вас бюджет?",
        "options": ["низкий", "средний", "высокий"],
    },
]


# ============================================================
#  ГЛАВНОЕ ПРИЛОЖЕНИЕ
# ============================================================
class ExpertSystemApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Экспертная система — Письменные принадлежности")
        self.geometry("800x600")
        self.minsize(700, 500)

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        # Загрузка базы знаний
        self.kb = KnowledgeBase("4.xml")
        self.engine = InferenceEngine(self.kb)

        self.current_question = 0  # индекс текущего вопроса
        self.history: list[int] = []  # история переходов для навигации назад

        self._build_ui()
        self._show_question()

    # ----------------------------------------------------------
    #  Построение интерфейса
    # ----------------------------------------------------------
    def _build_ui(self):
        # Заголовок
        self.title_label = ctk.CTkLabel(
            self,
            text="🖊️  Экспертная система: подбор письменных принадлежностей",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        self.title_label.pack(pady=(20, 10))

        # Рамка для контента
        self.content_frame = ctk.CTkFrame(self, corner_radius=12)
        self.content_frame.pack(fill="both", expand=True, padx=20, pady=10)

        # Вопрос
        self.question_label = ctk.CTkLabel(
            self.content_frame,
            text="",
            font=ctk.CTkFont(size=18),
            wraplength=600,
        )
        self.question_label.pack(pady=(30, 20))

        # Контейнер для кнопок-вариантов
        self.options_frame = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        self.options_frame.pack(fill="x", padx=20)

        # Навигация
        self.nav_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.nav_frame.pack(fill="x", padx=20, pady=10)

        self.btn_back = ctk.CTkButton(
            self.nav_frame, text="◀ Назад", width=140,
            command=self._go_back, state="disabled",
        )
        self.btn_back.pack(side="left", padx=10)

        self.btn_forward = ctk.CTkButton(
            self.nav_frame, text="Далее ▶", width=140,
            command=self._go_forward,
        )
        self.btn_forward.pack(side="right", padx=10)

        self.btn_restart = ctk.CTkButton(
            self.nav_frame, text="🔄 Начать заново", width=160,
            fg_color="orange", hover_color="darkorange",
            command=self._restart,
        )
        self.btn_restart.pack(side="right", padx=10)

        # Статус-бар
        self.status_label = ctk.CTkLabel(
            self, text="", font=ctk.CTkFont(size=12), text_color="gray"
        )
        self.status_label.pack(pady=(0, 10))

    # ----------------------------------------------------------
    #  Отображение текущего вопроса
    # ----------------------------------------------------------
    def _clear_options(self):
        for widget in self.options_frame.winfo_children():
            widget.destroy()

    def _show_question(self):
        self._clear_options()

        if self.current_question >= len(QUESTIONS):
            self._show_result()
            return

        q = QUESTIONS[self.current_question]
        self.question_label.configure(
            text=f"Вопрос {self.current_question + 1}/{len(QUESTIONS)}: {q['text']}"
        )

        # Кнопки вариантов ответа
        for option in q["options"]:
            btn = ctk.CTkButton(
                self.options_frame,
                text=option.capitalize(),
                width=200,
                command=lambda opt=option: self._select_answer(opt),
            )
            btn.pack(pady=5)

        # Показать текущий ответ если есть
        current_answer = self.engine.get_answer(q["param"])
        if current_answer:
            self.status_label.configure(text=f"Текущий ответ: {current_answer.capitalize()}")
        else:
            self.status_label.configure(text="Выберите вариант ответа")

        # Кнопка "Назад" активна если есть история
        self.btn_back.configure(state="normal" if self.history else "disabled")

    # ----------------------------------------------------------
    #  Выбор ответа
    # ----------------------------------------------------------
    def _select_answer(self, option: str):
        q = QUESTIONS[self.current_question]
        self.engine.set_answer(q["param"], option)
        self.history.append(self.current_question)
        self.current_question += 1
        self._show_question()

    # ----------------------------------------------------------
    #  Навигация назад
    # ----------------------------------------------------------
    def _go_back(self):
        if self.history:
            prev = self.history.pop()
            q = QUESTIONS[prev]
            self.engine.backward(q["param"])
            self.current_question = prev
            self._show_question()

    # ----------------------------------------------------------
    #  Навигация вперёд (пропуск вопроса)
    # ----------------------------------------------------------
    def _go_forward(self):
        if self.current_question < len(QUESTIONS) - 1:
            self.history.append(self.current_question)
            self.current_question += 1
            self._show_question()
        else:
            self._show_result()

    # ----------------------------------------------------------
    #  Показать результат
    # ----------------------------------------------------------
    def _show_result(self):
        self._clear_options()
        self.question_label.configure(
            text="✅  Рекомендация экспертной системы",
            font=ctk.CTkFont(size=20, weight="bold"),
        )

        results = self.engine.evaluate()

        if results:
            text = ""
            for i, prod in enumerate(results, 1):
                text += f"\n{'─' * 50}\n"
                text += f"📌 Вариант {i}: {prod['name']}\n"
                text += f"   Сфера: {prod['sphere']}\n"
                text += f"   Рекомендация:\n   {prod['recommendation']}\n"
        else:
            text = (
                "\nК сожалению, по вашим ответам не удалось подобрать "
                "точный вариант. Попробуйте изменить ответы или начать заново.\n\n"
                "Общая рекомендация: универсальная шариковая ручка "
                "подходит для большинства задач повседневного письма."
            )

        result_label = ctk.CTkLabel(
            self.content_frame,
            text=text,
            font=ctk.CTkFont(size=14),
            justify="left",
            wraplength=650,
        )
        result_label.pack(pady=20, padx=20, fill="x")

        # Кнопка экспорта
        export_btn = ctk.CTkButton(
            self.options_frame,
            text="💾 Сохранить результат в файл",
            command=lambda: self._export_result(results),
            width=250,
        )
        export_btn.pack(pady=10)

        self.btn_forward.configure(state="disabled")
        self.status_label.configure(text=f"Найдено вариантов: {len(results)}")

    # ----------------------------------------------------------
    #  Экспорт результата
    # ----------------------------------------------------------
    def _export_result(self, results: list[dict]):
        with open("result.txt", "w", encoding="utf-8") as f:
            f.write("Результат работы экспертной системы\n")
            f.write("=" * 50 + "\n\n")
            f.write("Ответы пользователя:\n")
            for k, v in self.engine.user_answers.items():
                f.write(f"  {k}: {v}\n")
            f.write("\nРекомендации:\n")
            for i, prod in enumerate(results, 1):
                f.write(f"\n{i}. {prod['name']}\n")
                f.write(f"   Сфера: {prod['sphere']}\n")
                f.write(f"   {prod['recommendation']}\n")
        self.status_label.configure(text="✅ Результат сохранён в result.txt")

    # ----------------------------------------------------------
    #  Перезапуск
    # ----------------------------------------------------------
    def _restart(self):
        self.engine = InferenceEngine(self.kb)
        self.current_question = 0
        self.history.clear()
        self.btn_forward.configure(state="normal")
        self._show_question()


# ============================================================
#  ЗАПУСК
# ============================================================
if __name__ == "__main__":
    app = ExpertSystemApp()
    app.mainloop()