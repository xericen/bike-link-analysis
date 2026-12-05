"""Strict JSON evidence boundaries: reject non-object roots and non-finite JSON constants."""
import json,math
def object_json(raw):
 def reject(value):raise ValueError("Non-finite JSON constant: "+value)
 def finite_float(value):
  number=float(value)
  if not math.isfinite(number):raise ValueError("JSON number overflow")
  return number
 result=json.loads(raw,parse_constant=reject,parse_float=finite_float)
 if not isinstance(result,dict):raise ValueError("Evidence must be a JSON object")
 return result
