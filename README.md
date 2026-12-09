# HDFS Monitor

Read-only Streamlit-панель для контроля объёма HDFS-папки и small files.

## Настройка

Все параметры находятся в `config.toml`:

- `hdfs.root` — общая контролируемая папка, по которой считается общий объём;
- `hdfs.hive_root` — вложенный каталог Hive-таблиц для аналитики;
- `hdfs.test_mode` — `true` для демо, `false` для реального HDFS;
- `analysis.small_file_threshold_mb` — граница small file;
- `analysis.replication_factor` — коэффициент физического объёма (по умолчанию 2);
- `analysis.project_path_level` — уровень каталога, который считается проектом;
- `analysis.folder_capacity_gb` — ёмкость папки для общего процента (`0` — не показывать процент);
- `analysis.age_buckets_days` — границы возрастных групп файлов;
- `analysis.extension_top_n` — количество расширений в детальной таблице;
- `analysis.age_extensions_enabled` — включает вкладку возраста/расширений; при `false` её расчёты полностью пропускаются;
- секция `users` — путь, лист и колонки Excel для связи HDFS ID с именем.
- секция `alerts` — лимиты графических уведомлений, включая общее допустимое количество small files.

Файл считается small file, если его размер строго меньше заданного порога. Все показатели объёма учитывают настроенную репликацию. Верхняя карточка объёма считается по `hdfs.root`, а пользователи, проекты и small files — только по `hdfs.hive_root`. Доля проекта считается от объёма Hive-каталога. Уведомления отображаются только внутри панели; внешних отправок нет. Предупреждения о превышении заданной ёмкости папки не показываются.

## Запуск

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

Для боевого запуска задайте реальные значения в `config.toml` и переключите `test_mode = false`. Приложение вызывает только команды чтения `hdfs dfs -test -e`, `hdfs dfs -du -s` и `hdfs dfs -ls -R`; операций записи и удаления в проекте нет.

## Проверка

```bash
python -m unittest discover -v
python -m compileall -q app.py hdfs_drive tests
```
