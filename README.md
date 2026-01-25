# quick start

```bash
uv sync # install dependencies
uv run thunder_move.py <文件夹> --once --log # 支持相对路径 运行一次
uv run thunder_move.py <文件夹> --gap 600 --log # 支持相对路径 持续监听 10min间隔
```


# mirror

```bash
# vim ~/.bashrc
export UV_INDEX_URL='https://mirrors.aliyun.com/pypi/simple/'
```
