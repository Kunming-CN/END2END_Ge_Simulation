"""Keep measured electrode windows and their shared sample support on a mixed readout clock."""
from __future__ import annotations

import numpy as np

import gegi_spatial_inputs as inputs
from gegi_spatial_inputs import W, joint

KIND = 'gegi_spatial_stream_v1'


def capture(event,context,neighbors):
    """Borrow the live context only for this callback, retaining the original signed codes."""
    digital = joint.digital
    codes = context['adc_codes']
    lo,hi = context['first_sample_index'],context['stop_sample_index']
    phase,period = context['adc_phase_ns'],context['sample_period_ns']
    trigger = event['trigger_time_ns']
    pivot = round((trigger-phase)/period)
    W.require(period==digital._DT and phase+pivot*period==trigger and context['volts_per_code']==digital._LSB_V
              and context['contact_ids']==list(digital.CONTACT_IDS) and codes.shape==(len(digital.CONTACT_IDS),hi-lo)
              and codes.dtype==np.dtype('<i2') and context['digital_timing_sha256']==digital.TIMING_SHA256
              and context['digital_profile_sha256']==digital.PROFILE_SHA256,
              'Keep the original ADC sampling clock, contact order and signed codes.')
    start = pivot-joint.TRIGGER_INDEX
    stop = start+len(joint.SAMPLE_NS)
    if start<0 or stop>context['acquisition_live_samples']:
        state = 'outside_live_time' if context['recording_length_scope']=='final' else 'outside_received_prefix'
    elif start<lo or stop>hi:
        state = 'incomplete_context'
    else:
        state = 'captured'
    window = codes[:,start-lo:stop-lo] if state=='captured' else None
    measured = inputs.measure(event,window,neighbors)
    metadata = {k:v for k,v in context.items() if k!='adc_codes'}
    return dict(id=context['readout_trigger_id'],rejection=context['readout_rejection_reason'],
                trigger_time_ns=trigger,flags=event['flags'],window_status=state,window_span=[start,stop],
                context=metadata,context_sha256=inputs.selection._digest(codes.tobytes()),measured=measured)


class Windows:
    """Use as on_readout_context for one stream. Retain the stream's own checkpoint separately."""
    def __init__(self,channels,*,observe=None):
        self.neighbors = inputs.dual._strip_neighbors(channels)
        self.observe = observe
        self.rows = []

    @classmethod
    def restore(cls,channels,previous,checkpoint,*,observe=None,**callbacks):
        from gegi_streaming_readout import StreamingReadout
        W.require(previous['kind']==KIND and previous['status']=='open'
                  and previous['checkpoint_sha256']==inputs.selection._digest(W.encoded(checkpoint)),
                  'Resume with the original two-pole state and open clock.')
        receiver = cls(channels,observe=observe)
        receiver.rows.extend(previous['rows'])
        return receiver,StreamingReadout.restore(checkpoint,on_readout_context=receiver,**callbacks)

    def __call__(self,event,context):
        row = capture(event,context,self.neighbors)
        W.require(row['id']==len(self.rows)+1,'Keep all readout IDs including rejected rises.')
        if self.rows:
            prior = self.rows[-1]['context']
            W.require(context['adc_phase_ns']==prior['adc_phase_ns'] and
                      context['acquisition_baseline_v']==prior['acquisition_baseline_v'] and
                      context['streaming_producer_sha256']==prior['streaming_producer_sha256'],
                      'Use the same recording clock, baseline and producer throughout.')
        self.rows.append(row)
        if self.observe:
            self.observe(event,context)

    def snapshot(self,stats,checkpoint=None):
        """Keep overlap components by digital context, including incomplete fitting windows."""
        accepted = sum(r['rejection'] is None for r in self.rows)
        opened = stats['status']=='open'
        W.require(stats['status'] in ('open','completed') and opened==(checkpoint is not None)
                  and accepted==stats['accepted_trigger_count']
                  and len(self.rows)-accepted==stats['rejected_rise_count'],
                  'Keep open watermarks, accepted triggers and rejected rises together.')
        spans = []
        def begin(r):
            return r['context']['first_sample_index']
        for row in sorted(self.rows,key=begin):
            lo,hi = begin(row),row['context']['stop_sample_index']
            if not spans or spans[-1]['stop']<=lo:
                spans.append(dict(first=lo,stop=hi,ids=[]))
            spans[-1]['stop'] = max(hi,spans[-1]['stop'])
            spans[-1]['ids'].append(row['id'])
        result = dict(kind=KIND,status=stats['status'],rows=list(self.rows),overlap=spans,
                      committed=accepted,count=None if opened else accepted,adc_digest=stats['adc_digest'])
        if opened:
            W.require(not checkpoint['finalized'] and checkpoint['trigger_count']==len(self.rows)
                      and checkpoint['accepted_count']==accepted
                      and checkpoint['digest_chain_sha256']==stats['adc_digest']['chain_sha256'],
                      'Use the live checkpoint and complete committed prefix.')
            result.update(input_watermark_ns=checkpoint['input_watermark_ns'],
                          checkpoint_sha256=inputs.selection._digest(W.encoded(checkpoint)))
        return result
