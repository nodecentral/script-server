'use strict';

import {computeHidden, evaluateRule, filterVisibleValues} from '@/main-app/utils/visibility';
import {renderGuideMarkdown, slugify, splitGuide} from '@/main-app/components/scripts/ScriptGuidePanel';
import cases from './visibility_cases.json';

describe('visible_if shared cases (same file as the Python tests)', function () {
    cases.rules.forEach((testCase, index) => {
        it('rule case ' + index + ': ' + JSON.stringify(testCase.rule) + ' with ' + JSON.stringify(testCase.values), function () {
            expect(evaluateRule(testCase.rule, testCase.values)).toBe(testCase.visible);
        });
    });

    cases.chains.forEach((testCase, index) => {
        it('chain case ' + index, function () {
            const parameters = testCase.parameters.map(p => ({name: p.name, visibleIf: p.visible_if}));
            const hidden = Array.from(computeHidden(parameters, testCase.values)).sort();
            expect(hidden).toEqual([...testCase.hidden].sort());
        });
    });
});

describe('filterVisibleValues', function () {
    const parameters = [
        {name: 'action'},
        {name: 'folder', visibleIf: {action: 'backup'}},
        {name: 'note'}
    ];

    it('drops hidden values', function () {
        expect(filterVisibleValues(parameters, {action: 'restore', folder: '/x', note: 'n'}))
            .toEqual({action: 'restore', note: 'n'});
    });

    it('keeps shown values', function () {
        expect(filterVisibleValues(parameters, {action: 'backup', folder: '/x'}))
            .toEqual({action: 'backup', folder: '/x'});
    });

    it('leaves runners without parameters alone', function () {
        expect(filterVisibleValues([], {a: 1})).toEqual({a: 1});
    });
});

describe('Script guide', function () {
    it('splits on ## headings, intro goes into the first tab', function () {
        const tabs = splitGuide('Intro line\n\n## How it works\nStep 1\n\n## Fields\nEntry\n```\n## not a heading\n```');
        expect(tabs.map(t => t.title)).toEqual(['How it works', 'Fields']);
        expect(tabs[0].markdown).toContain('Intro line');
        expect(tabs[0].markdown).toContain('Step 1');
        expect(tabs[1].markdown).toContain('## not a heading');
    });

    it('a guide with no headings is one tab', function () {
        expect(splitGuide('Just text').map(t => t.title)).toEqual(['Guide']);
    });

    it('slugs match help_anchor', function () {
        expect(slugify('How it works!')).toBe('how-it-works');
        expect(slugify('Entry')).toBe('entry');
    });

    it('points relative pictures at the help endpoint and strips scripts', function () {
        const html = renderGuideMarkdown('![pic](form_demo/step%201.png)\n\n<script>alert(1)</script>\n\n[ext](https://example.com) [app](/#/Hello%20World)', 'Form Demo');
        expect(html).toContain('src="scripts/Form%20Demo/help/form_demo/step%201.png"');
        expect(html).not.toContain('<script');
        expect(html).toContain('target="_blank"');
        expect(html).toContain('target="_top"');
    });
});
