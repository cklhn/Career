<script setup lang="ts">
import { ref } from 'vue'
const emit = defineEmits<{
  submit: [payload: { content: string; actual_hours: number; checkin_type: string; makeup_reason: string | null; proof_url: string | null }]
  close: []
}>()
const content = ref('')
const hours = ref(1)
const checkinType = ref('NORMAL')
const makeupReason = ref('')
const proof = ref('')
</script>

<template>
  <div role="dialog" class="checkin-dialog">
    <h3>任务打卡</h3>
    <label>打卡类型
      <select v-model="checkinType">
        <option value="NORMAL">当日正常打卡</option>
        <option value="MAKEUP">补卡（需填写补卡说明）</option>
      </select>
    </label>
    <label v-if="checkinType === 'MAKEUP'">补卡原因<input v-model="makeupReason" placeholder="说明未当日提交的原因" /></label>
    <label>完成内容与心得<textarea v-model="content" data-test="content" placeholder="请具体说明本次学习或实践产出" /></label>
    <label>实际投入小时<input v-model.number="hours" data-test="hours" type="number" min="0.1" step="0.1" /></label>
    <label>证明材料链接（可选）<input v-model="proof" type="url" placeholder="https://github.com/..." /></label>
    <div class="actions">
      <button
        data-test="submit-checkin"
        @click="emit('submit', { content, actual_hours: hours, checkin_type: checkinType, makeup_reason: checkinType === 'MAKEUP' ? makeupReason : null, proof_url: proof || null })"
      >提交打卡</button>
      <button type="button" class="secondary" @click="emit('close')">取消</button>
    </div>
  </div>
</template>

<style scoped>
.checkin-dialog { padding: 1.25rem; background: #f8fafc; border: 2px solid #0d9488; border-radius: 14px; display: grid; gap: .75rem; }
label { display: grid; gap: .35rem; }
.actions { display: flex; gap: .6rem; }
.secondary { background: white; color: #334155; border: 1px solid #cbd5e1; box-shadow: none; }
</style>
