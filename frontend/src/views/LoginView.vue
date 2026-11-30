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
  background: var(--color-slate-50);
}

.login-card {
  width: 100%;
  max-width: 400px;
  padding: 32px;
  background: var(--color-bg);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-md);
  animation: slide-up 0.2s var(--ease-out);
}

.brand {
  text-align: center;
  margin-bottom: 24px;
}

/* 品牌图标：实色企业蓝，不使用渐变 */
.brand-icon {
  width: 52px;
  height: 52px;
  margin: 0 auto 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--color-primary);
  color: #fff;
  font-size: 26px;
  font-weight: 700;
  border-radius: 12px;
}

.brand h1 {
  margin: 0;
  font-size: 30px;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--color-text-strong);
}

.brand p {
  margin-top: 4px;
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
  padding: 10px;
  border: none;
  background: transparent;
  color: var(--color-text-subtle);
  cursor: pointer;
  font-size: 14px;
  font-weight: 500;
  transition: color var(--transition-fast);
}

.tabs button:hover {
  color: var(--color-slate-700);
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
  background: var(--color-primary);
}

.form-group {
  margin-bottom: 16px;
}

.form-group label {
  display: block;
  margin-bottom: 6px;
  color: var(--color-slate-700);
  font-size: 14px;
  font-weight: 500;
}

.form-group input {
  width: 100%;
  box-sizing: border-box;
  padding: 8px 12px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-bg);
  color: var(--color-slate-900);
  outline: none;
  font-size: 16px;
  transition:
    border-color var(--transition-fast),
    box-shadow var(--transition-fast);
}

.form-group input:hover {
  border-color: var(--color-slate-400);
}

/* 2px 焦点环 + 2px offset，不改变盒子尺寸 */
.form-group input:focus {
  border-color: var(--color-primary-500);
  box-shadow:
    0 0 0 2px #fff,
    0 0 0 4px var(--color-focus);
}

.submit-button {
  width: 100%;
  padding: 10px 16px;
  margin-top: 8px;
  background: var(--color-primary);
  color: #fff;
  border: none;
  border-radius: var(--radius-md);
  font-size: 15px;
  font-weight: 500;
  box-shadow: var(--shadow-xs);
  transition:
    background var(--transition-fast),
    transform var(--transition-fast),
    box-shadow var(--transition-fast);
}

.submit-button:hover:not(:disabled) {
  background: var(--color-primary-hover);
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.submit-button:active:not(:disabled) {
  transform: scale(0.98);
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