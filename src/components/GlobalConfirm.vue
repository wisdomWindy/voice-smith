<script setup lang="ts">
import ConfirmDialog from './ConfirmDialog.vue'
import { confirmState, settleConfirm } from '../lib/dialog'
</script>

<template>
  <ConfirmDialog
    :open="confirmState.open"
    :title="confirmState.title"
    :message="confirmState.message"
    :confirm-text="confirmState.confirmText"
    :cancel-text="confirmState.cancelText"
    :danger="confirmState.danger"
    @confirm="settleConfirm(true)"
    @cancel="settleConfirm(false)"
  />
</template>
