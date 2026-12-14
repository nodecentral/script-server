import {axiosInstance} from '@/common/utils/axios_utils';
import clone from 'lodash/clone';
import {parametersToFormData} from '@/main-app/store/mainStoreHelper';
import {filterVisibleValues} from '@/main-app/utils/visibility';

export default {
    state: {},
    namespaced: true,
    actions: {
        schedule({state, commit, dispatch, rootState}, {scheduleSetup}) {
            const parameterValues = clone(rootState.scriptSetup.parameterValues);
            const scriptName = rootState.scriptConfig.scriptConfig.name;

            // visible_if: hidden fields keep their values in the form, but aren't sent
            const formData = parametersToFormData(
                filterVisibleValues(rootState.scriptConfig.parameters, parameterValues));
            formData.append('__script_name', scriptName);
            formData.append('__schedule_config', JSON.stringify(scheduleSetup))

            return axiosInstance.post('schedule', formData)
                .catch(e => {
                    if (e.response.status === 422) {
                        e.userMessage = e.response.data;
                    }
                    throw e;
                });
        },
    }
}
