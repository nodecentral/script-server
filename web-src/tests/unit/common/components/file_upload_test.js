'use strict';

import {mount} from '@vue/test-utils';
import FileUpload from '@/common/components/file_upload'
import {vueTicks} from '../../test_utils'

// 3.7.0: label above, a Choose file button, the file name or "No file chosen", a clear button
describe('Test file upload', function () {

    function create(config, value) {
        return mount(FileUpload, {propsData: {config, value}, attachTo: document.body});
    }

    it('shows the label, a Choose file button and No file chosen', function () {
        const upload = create({name: 'statement', label: 'Statement file'}, null);
        expect(upload.find('.file-upload-field-label').text()).toBe('Statement file');
        expect(upload.find('.file-upload-button').text()).toContain('Choose file');
        expect(upload.find('.file-upload-field-value').text()).toBe('No file chosen');
        expect(upload.find('.file-upload-field-value').classes()).toContain('empty');
        expect(upload.find('.file-upload-clear').exists()).toBeFalse();
        upload.destroy();
    });

    it('shows the chosen file and offers to remove it', function () {
        const file = new File(['a,b'], 'statement.csv');
        const upload = create({name: 'statement'}, file);
        expect(upload.find('.file-upload-field-value').text()).toBe('statement.csv');
        expect(upload.find('.file-upload-button').text()).toContain('Change file');
        expect(upload.find('.file-upload-clear').exists()).toBeTrue();
        upload.destroy();
    });

    it('has no remove button when required', function () {
        const file = new File(['a,b'], 'statement.csv');
        const upload = create({name: 'statement', required: true}, file);
        expect(upload.find('.file-upload-clear').exists()).toBeFalse();
        upload.destroy();
    });

    it('removing the file sends an empty value', async function () {
        const file = new File(['a,b'], 'statement.csv');
        const upload = create({name: 'statement'}, file);
        await upload.find('.file-upload-clear').trigger('click');
        await vueTicks();
        const inputs = upload.emitted('input');
        expect(inputs[inputs.length - 1][0]).toBeNil();
        upload.destroy();
    });

    it('reports required when empty', function () {
        const upload = create({name: 'statement', required: true}, null);
        const errors = upload.emitted('error');
        expect(errors[errors.length - 1][0]).toBe('required');
        upload.destroy();
    });

    it('two fields with the same name get different ids', function () {
        const a = create({name: 'f'}, null);
        const b = create({name: 'f'}, null);
        expect(a.find('input[type=file]').element.id).not.toBe(b.find('input[type=file]').element.id);
        a.destroy();
        b.destroy();
    });
});
