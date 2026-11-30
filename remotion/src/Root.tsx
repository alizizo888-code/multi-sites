import React from 'react';
import {Composition} from 'remotion';
import {Oxygen, oxygenDuration, OxygenProps} from './Oxygen';
import {Dialogue, DialogueProps} from './Dialogue';

// فيلم أكسجين: يشتغل لوحده (موشن كامل) أو فوق مشاهد Flow (clips) + ترجمة متزامنة + خاتمة.
export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="Oxygen"
        component={Oxygen}
        fps={30}
        width={1080}
        height={1920}
        durationInFrames={900}
        calculateMetadata={({props}) => ({durationInFrames: oxygenDuration(props as OxygenProps, 30)})}
        defaultProps={{
          mode: 'standalone',
          service: 'صيانة مكيفات',
          city: 'مكة المكرمة وجدة',
          hook: 'مكيفك وقف… والجو نار؟',
          errorCode: 'E4',
          errorMeaning: 'حساس الحرارة',
          fixLine: 'فنيين أكسجين يجونك بسرعة',
          resultLine: 'رجع يبرّد… زي الثلج',
          phones: ['0549423050', '0536554731'],
          site: 'oxygen11.com',
          services: ['صيانة', 'غسيل', 'تركيب', 'غرف تبريد'],
          clips: [],
          captions: [
            {text: 'جدة… الساعة ثنتين الظهر', startMs: 2300, endMs: 4800, speaker: 'الراوي'},
            {text: 'المكيف طفى وطلع له E4!', startMs: 9500, endMs: 12500, speaker: 'العميل'},
            {text: 'صورة وحدة على الواتساب… والفني في الطريق', startMs: 17200, endMs: 20300, speaker: 'الراوي'},
            {text: 'أكسجين… أي كود على مكيفك، عندنا له حل', startMs: 20500, endMs: 22900, speaker: 'الراوي'},
          ],
          music: '',
          voice: '',
        }}
      />
      <Composition
        id="OxygenDialogue"
        component={Dialogue}
        fps={30}
        width={1080}
        height={1920}
        durationInFrames={900}
        calculateMetadata={({props}) => ({durationInFrames: Math.ceil(((props as DialogueProps).totalMs / 1000) * 30)})}
        defaultProps={{title: '', service: '', city: '', phones: [], site: '', services: [], scenes: [], lines: [], endStartMs: 0, totalMs: 30000, music: ''}}
      />
    </>
  );
};
