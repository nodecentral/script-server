// The caption a form field shows (3.3.0): the runner's "label" if it has one, else the
// parameter name as before, with " *" for required fields.
export function parameterLabel(config) {
    if (!config) {
        return '';
    }
    const text = config.label || config.name || '';
    return config.required ? text + ' *' : text;
}
