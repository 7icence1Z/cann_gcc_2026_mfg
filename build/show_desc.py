# -*- coding: utf-8 -*-
import io
import json

d = json.load(io.open(r'data/prob_6af1ca066bd0f9be379a6c84.json', encoding='utf-8'))
print(d['desc'])
