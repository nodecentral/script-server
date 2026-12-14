"""visible_if: when a runner parameter is shown (and sent) at all.

A rule is a dict, evaluated against the current values of the parameters ABOVE
the one it belongs to:

    {"action": "set"}                       equals
    {"action": ["set", "rotate"]}           any of
    {"entry": {"not": "x"}}                 not equal (a list: none of)
    {"note": {"empty": false}}              filled in (true: left empty)
    {"action": "set", "mode": "manual"}     several keys: all must match
    {"any": [rule, rule]}                   either
    {"all": [rule, rule]}                   both (same as several keys)

Values compare as strings; booleans (no_value flags, true/false) as
"true"/"false". A multiselect matches when any picked value matches. A hidden
parameter counts as empty for the rules below it, so chains open one level at
a time.

The same rules are implemented in web-src/src/main-app/utils/visibility.js;
both are tested against web-src/tests/unit/main-app/utils/visibility_cases.json.
"""

OPERATOR_KEYS = ('not', 'empty')
COMBINATOR_KEYS = ('any', 'all')


class VisibilityRuleException(Exception):
    pass


def _to_strings(value):
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in _to_strings(v)]
    if isinstance(value, bool):
        return ['true' if value else 'false']
    text = str(value)
    if text == '':
        return []
    return [text]


def _expected_strings(expected):
    if isinstance(expected, (list, tuple)):
        return [s for e in expected for s in _to_strings(e)]
    return _to_strings(expected)


def _is_empty(value):
    return len(_to_strings(value)) == 0


def _matches_condition(condition, value):
    actual = _to_strings(value)

    if isinstance(condition, dict):
        result = True
        if 'empty' in condition:
            result = result and (_is_empty(value) == bool(condition['empty']))
        if 'not' in condition:
            forbidden = _expected_strings(condition['not'])
            result = result and not any(a in forbidden for a in actual)
        return result

    expected = _expected_strings(condition)
    return any(a in expected for a in actual)


def evaluate(rule, values):
    """True if a parameter with this visible_if rule is shown. values: name -> value."""
    if rule is None:
        return True

    for key, condition in rule.items():
        if key == 'any':
            if not any(evaluate(sub, values) for sub in condition):
                return False
        elif key == 'all':
            if not all(evaluate(sub, values) for sub in condition):
                return False
        elif not _matches_condition(condition, values.get(key)):
            return False

    return True


def referenced_names(rule):
    names = []
    if not rule:
        return names
    for key, condition in rule.items():
        if key in COMBINATOR_KEYS:
            for sub in condition:
                names.extend(referenced_names(sub))
        else:
            names.append(key)
    return names


def validate_rule(rule, parameter_name, earlier_parameters):
    """Raises VisibilityRuleException if the rule is malformed or refers to a parameter
    that isn't above this one. earlier_parameters: name -> ParameterModel, in order."""
    if rule is None:
        return
    if not isinstance(rule, dict) or not rule:
        raise VisibilityRuleException('visible_if should be a non-empty object, like {"action": "set"}')

    for key, condition in rule.items():
        if key in COMBINATOR_KEYS:
            if not isinstance(condition, list) or not condition:
                raise VisibilityRuleException('visible_if "' + key + '" should be a non-empty list of rules')
            for sub in condition:
                validate_rule(sub, parameter_name, earlier_parameters)
            continue

        if key == parameter_name:
            raise VisibilityRuleException('visible_if refers to the parameter itself')

        if key not in earlier_parameters:
            raise VisibilityRuleException(
                'visible_if refers to "' + key + '", which is not a parameter above this one')

        if earlier_parameters[key].secure:
            raise VisibilityRuleException(
                'visible_if can\'t depend on "' + key + '": it is secure, so its value can\'t be compared')

        if isinstance(condition, dict):
            unknown = [k for k in condition if k not in OPERATOR_KEYS]
            if unknown or not condition:
                raise VisibilityRuleException(
                    'visible_if "' + key + '" supports only ' + str(list(OPERATOR_KEYS)) + ', got ' + str(unknown))


def compute_hidden(parameters, value_getter):
    """Names of parameters hidden by their visible_if, top to bottom, with hidden
    parameters counting as empty for the ones below. value_getter(parameter) -> user value."""
    effective = {}
    hidden = set()
    for parameter in parameters:
        rule = getattr(parameter, 'visible_if', None)
        if rule is not None and not evaluate(rule, effective):
            hidden.add(parameter.name)
            effective[parameter.name] = None
        else:
            effective[parameter.name] = value_getter(parameter)
    return hidden


def to_ui_values(rule, parameters_by_name):
    """The same rule, with values written as script values translated to what the form shows.

    A list parameter with values_ui_mapping holds its label ("Back up") on the form and in the
    model, while a rule is naturally written with the script value ("backup"). Values that
    aren't in a mapping (labels, or parameters without one) are kept as they are, so both work."""
    if rule is None:
        return None

    result = {}
    for key, condition in rule.items():
        if key in COMBINATOR_KEYS:
            result[key] = [to_ui_values(sub, parameters_by_name) for sub in condition]
            continue

        parameter = parameters_by_name.get(key)
        mapper = getattr(parameter, '_ui_value_mapper', None)

        def map_value(value):
            if mapper is None or isinstance(value, bool) or value is None:
                return value
            if isinstance(value, (list, tuple)):
                return [map_value(v) for v in value]
            return mapper.map_to_ui_value(value)

        if isinstance(condition, dict):
            mapped = dict(condition)
            if 'not' in mapped:
                mapped['not'] = map_value(mapped['not'])
            result[key] = mapped
        else:
            result[key] = map_value(condition)
    return result
