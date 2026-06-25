from aiogram.fsm.state import State, StatesGroup


class SettingsForm(StatesGroup):
    waiting_for_time = State()
    waiting_for_count = State()
