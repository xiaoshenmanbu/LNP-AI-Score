"""流程里可预期的失败。设备层和编排层共用，避免互相引用。"""


class GateError(Exception):
    """这一步还不满足启动条件。"""


class BusyError(Exception):
    """已经有步骤在执行。"""


class StepAborted(Exception):
    """操作员中止了当前步骤。"""
