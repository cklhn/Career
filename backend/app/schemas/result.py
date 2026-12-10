from typing import Generic, TypeVar

from pydantic import BaseModel

DataT = TypeVar("DataT")


class Result(BaseModel, Generic[DataT]):
    """新版 API 的统一响应结构。"""

    code: int | str = 0
    message: str = "成功"
    data: DataT | None = None
    trace_id: str


def success(data: DataT, trace_id: str, message: str = "成功") -> Result[DataT]:
    return Result(code=0, message=message, data=data, trace_id=trace_id)
