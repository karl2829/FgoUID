# -*- coding: utf-8 -*-
"""数据库结构版本。

只要 fgo.db 的表结构或字段语义发生不兼容变化，就必须递增这个数字；
每日同步发布 DB 前会把它和线上插件支持的版本比对，避免旧代码读新库。
"""
from __future__ import annotations

DB_SCHEMA_VERSION = 1
