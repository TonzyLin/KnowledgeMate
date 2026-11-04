<template>
  <div class="login-page">
    <div class="login-card">
      <div class="brand">
        <div class="brand-icon">K</div>
        <h1>KnowledgeMate</h1>
        <p>你的智能知识库助手</p>
      </div>

      <div class="tabs">
        <button
          :class="{ active: mode === 'login' }"
          @click="switchMode('login')"
        >
          登录
        </button>

        <button
          :class="{ active: mode === 'register' }"
          @click="switchMode('register')"
        >
          注册
        </button>
      </div>

      <form @submit.prevent="handleSubmit">
        <div class="form-group">
          <label>用户名</label>
          <input
            v-model.trim="form.username"
            type="text"
            placeholder="请输入用户名"
            minlength="3"
            maxlength="50"
            autocomplete="username"
            required
          />
        </div>

        <div class="form-group">
          <label>密码</label>
          <input
            v-model="form.password"
            type="password"
            placeholder="请输入密码"
            minlength="8"
            maxlength="128"
            :autocomplete="
              mode === 'login'
                ? 'current-password'
                : 'new-password'
            "
            required
          />
        </div>

        <div
          v-if="mode === 'register'"
          class="form-group"
        >
          <label>确认密码</label>
          <input
            v-model="confirmPassword"
            type="password"
            placeholder="请再次输入密码"
            minlength="8"
            maxlength="128"
            autocomplete="new-password"
            required
          />
        </div>

        <div v-if="errorMessage" class="error-message">
          {{ errorMessage }}
        </div>

        <div v-if="successMessage" class="success-message">
          {{ successMessage }}
        </div>

        <button
          class="submit-button"
          type="submit"
          :disabled="loading"
        >
          {{
            loading
              ? '请稍候...'
              : mode === 'login'
                ? '登录'
                : '创建账户'
          }}
        </button>
      </form>

      <div class="footer">
        KnowledgeMate · AI Knowledge Assistant
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { login, register } from '../api/auth'

const router = useRouter()

type AuthMode = 'login' | 'register'

const mode = ref<AuthMode>('login')
const loading = ref(false)

const errorMessage = ref('')
const successMessage = ref('')
const confirmPassword = ref('')

const form = reactive({
  username: '',
  password: '',
})

function switchMode(nextMode: AuthMode) {
  mode.value = nextMode
  errorMessage.value = ''
  successMessage.value = ''
  confirmPassword.value = ''
}

async function handleSubmit() {
  errorMessage.value = ''
  successMessage.value = ''

  if (form.username.length < 3 || form.username.length > 50) {
    errorMessage.value = '用户名长度必须为 3–50 个字符'
    return
  }

  if (form.password.length < 8 || form.password.length > 128) {
    errorMessage.value = '密码长度必须为 8–128 个字符'
    return
  }

  if (mode.value === 'register') {
    if (form.password !== confirmPassword.value) {
      errorMessage.value = '两次输入的密码不一致'
      return
    }
  }

  loading.value = true

  try {
    if (mode.value === 'register') {
      await register({
        username: form.username,
        password: form.password,
      })

      successMessage.value = '注册成功，请登录'

      form.password = ''
      confirmPassword.value = ''

      mode.value = 'login'
      return
    }

    const response = await login({
      username: form.username,
      password: form.password,
    })

    if (!response?.access_token) {
      throw new Error('登录响应中没有 access_token')
    }

    // 令牌由 api/auth.ts 写入内存，这里不再触碰 localStorage
    await router.replace('/')

  } catch (error: unknown) {
    errorMessage.value =
      error instanceof Error
        ? error.message
        : '操作失败，请稍后重试'
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  position: relative;
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  overflow: hidden;
  background:
    linear-gradient(135deg, #f4f6ff 0%, #f8fafc 48%, #eef2ff 100%);
}

/* 背景装饰光斑 */
.login-page::before,
.login-page::after {
  content: '';
  position: absolute;
  border-radius: 50%;
  filter: blur(8px);
  pointer-events: none;
}

.login-page::before {
  width: 420px;
  height: 420px;
  top: -140px;
  left: -120px;
  background: radial-gradient(
    circle,
    rgba(99, 102, 241, 0.16),
    transparent 70%
  );
}

.login-page::after {
  width: 480px;
  height: 480px;
  bottom: -180px;
  right: -140px;
  background: radial-gradient(
    circle,
    rgba(129, 140, 248, 0.14),
    transparent 70%
  );
}

.login-card {
  position: relative;
  z-index: 1;
  width: 100%;
  max-width: 420px;
  padding: 38px 36px 30px;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid rgba(226, 232, 240, 0.8);
  border-radius: 18px;
  box-shadow:
    0 24px 60px -18px rgba(30, 41, 59, 0.18),
    0 6px 18px -8px rgba(79, 70, 229, 0.12);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  animation: slide-up 0.45s var(--ease-out);
}

.brand {
  text-align: center;
  margin-bottom: 28px;
}

.brand-icon {
  width: 56px;
  height: 56px;
  margin: 0 auto 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #818cf8 0%, #6366f1 45%, #4f46e5 100%);
  color: #fff;
  font-size: 28px;
  font-weight: 700;
  border-radius: 16px;
  box-shadow:
    0 10px 24px -8px rgba(79, 70, 229, 0.55),
    inset 0 1px 0 rgba(255, 255, 255, 0.3);
}

.brand h1 {
  margin: 0;
  font-size: 25px;
  color: var(--color-text-strong);
  letter-spacing: -0.4px;
}

.brand p {
  margin-top: 6px;
  color: var(--color-text-subtle);
  font-size: 14px;
}

.tabs {
  display: flex;
  border-bottom: 1px solid var(--color-border);
  margin-bottom: 24px;
}

.tabs button {
  position: relative;
  flex: 1;
  padding: 12px;
  border: none;
  background: transparent;
  color: var(--color-text-subtle);
  cursor: pointer;
  font-size: 15px;
  transition: color var(--transition-fast);
}

.tabs button:hover {
  color: var(--color-slate-600);
}

.tabs button.active {
  color: var(--color-primary);
  font-weight: 600;
}

.tabs button.active::after {
  content: '';
  position: absolute;
  left: 20%;
  right: 20%;
  bottom: -1px;
  height: 2px;
  border-radius: 2px;
  background: linear-gradient(90deg, #818cf8, #4f46e5);
}

.form-group {
  margin-bottom: 18px;
}

.form-group label {
  display: block;
  margin-bottom: 8px;
  color: var(--color-slate-600);
  font-size: 13.5px;
  font-weight: 600;
}

.form-group input {
  width: 100%;
  box-sizing: border-box;
  padding: 12px 14px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  color: var(--color-slate-800);
  outline: none;
  font-size: 14px;
  transition:
    border-color var(--transition-fast),
    box-shadow var(--transition-fast);
}

.form-group input:hover {
  border-color: var(--color-slate-400);
}

.form-group input:focus {
  border-color: var(--color-primary-500);
  box-shadow: 0 0 0 3.5px rgba(99, 102, 241, 0.15);
}

.submit-button {
  width: 100%;
  padding: 13px;
  margin-top: 10px;
  background: linear-gradient(135deg, #6366f1, #4f46e5);
  color: #fff;
  border: none;
  border-radius: var(--radius-md);
  font-size: 15px;
  font-weight: 600;
  box-shadow: var(--shadow-primary-sm);
  transition:
    transform var(--transition-fast),
    box-shadow var(--transition-fast),
    filter var(--transition-fast);
}

.submit-button:hover:not(:disabled) {
  filter: brightness(1.06);
  transform: translateY(-1px);
  box-shadow: var(--shadow-primary);
}

.submit-button:active:not(:disabled) {
  transform: translateY(0);
}

.submit-button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.error-message,
.success-message {
  margin-bottom: 16px;
  padding: 10px 13px;
  border-radius: var(--radius-md);
  font-size: 13px;
  line-height: 1.5;
}

.error-message {
  color: var(--color-danger-700);
  background: var(--color-danger-50);
  border: 1px solid var(--color-danger-100);
}

.success-message {
  color: var(--color-success-700);
  background: var(--color-success-50);
  border: 1px solid var(--color-success-100);
}

.footer {
  margin-top: 26px;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-subtle);
}
</style>