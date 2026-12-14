// visible_if (3.3.0): when a runner parameter is shown and sent.
// Mirrors src/model/visibility.py - both run tests/unit/main-app/utils/visibility_cases.json,
// so the form and the server always agree on what is hidden.

function toStrings(value) {
    if (value === null || value === undefined) {
        return [];
    }
    if (Array.isArray(value)) {
        return value.flatMap(toStrings);
    }
    if (typeof value === 'boolean') {
        return [value ? 'true' : 'false'];
    }
    const text = String(value);
    return text === '' ? [] : [text];
}

function isEmpty(value) {
    return toStrings(value).length === 0;
}

function matchesCondition(condition, value) {
    const actual = toStrings(value);

    if (condition !== null && typeof condition === 'object' && !Array.isArray(condition)) {
        let result = true;
        if ('empty' in condition) {
            result = result && (isEmpty(value) === Boolean(condition.empty));
        }
        if ('not' in condition) {
            const forbidden = toStrings(condition.not);
            result = result && !actual.some(a => forbidden.includes(a));
        }
        return result;
    }

    const expected = toStrings(condition);
    return actual.some(a => expected.includes(a));
}

export function evaluateRule(rule, values) {
    if (rule === null || rule === undefined) {
        return true;
    }

    for (const [key, condition] of Object.entries(rule)) {
        if (key === 'any') {
            if (!condition.some(sub => evaluateRule(sub, values))) {
                return false;
            }
        } else if (key === 'all') {
            if (!condition.every(sub => evaluateRule(sub, values))) {
                return false;
            }
        } else if (!matchesCondition(condition, values[key])) {
            return false;
        }
    }
    return true;
}

// Names of hidden parameters, top to bottom; a hidden parameter counts as empty below it.
// Each parameter: {name, visibleIf}.
export function computeHidden(parameters, values) {
    const effective = {};
    const hidden = new Set();

    for (const parameter of (parameters || [])) {
        const rule = parameter.visibleIf;
        if (rule && !evaluateRule(rule, effective)) {
            hidden.add(parameter.name);
            effective[parameter.name] = null;
        } else {
            effective[parameter.name] = values ? values[parameter.name] : undefined;
        }
    }
    return hidden;
}

export function visibleParameterNames(parameters, values) {
    const hidden = computeHidden(parameters, values);
    return (parameters || []).map(p => p.name).filter(name => !hidden.has(name));
}

// Only the values of shown parameters: what Execute and Schedule send.
export function filterVisibleValues(parameters, values) {
    if (!parameters || !parameters.length) {
        return values;
    }
    const hidden = computeHidden(parameters, values);
    const result = {};
    for (const [name, value] of Object.entries(values || {})) {
        if (!hidden.has(name)) {
            result[name] = value;
        }
    }
    return result;
}
