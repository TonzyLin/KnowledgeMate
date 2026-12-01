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
  padding: 32px 24px;
  overflow: hidden;
  background: var(--clay-page-bg);
}

/* 柔和的粉彩粘土漂浮装饰球 */
.login-page::before,
.login-page::after {
  content: '';
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
  z-index: 0;
}

.login-page::before {
  width: 320px;
  height: 320px;
  top: -80px;
  left: -60px;
  background: radial-gradient(circle at 32% 32%, #fff6fb 0%, #f8b4d9 65%, #f095c8 100%);
  opacity: 0.6;
  box-shadow:
    inset 18px 18px 36px rgba(255, 255, 255, 0.7),
    inset -14px -14px 28px rgba(219, 112, 147, 0.25),
    18px 18px 40px rgba(248, 180, 217, 0.35);
}

.login-page::after {
  width: 360px;
  height: 360px;
  right: -90px;
  bottom: -100px;
  background: radial-gradient(circle at 30% 30%, #f5f2ff 0%, #c4b5fd 65%, #a7f3d0 100%);
  opacity: 0.58;
  box-shadow:
    inset 18px 18px 36px rgba(255, 255, 255, 0.75),
    inset -14px -14px 28px rgba(109, 77, 194, 0.2),
    18px 18px 40px rgba(196, 181, 253, 0.32);
}

/* Hero 容器：48px 超大圆角、奶油渐变、内外双阴影 */
.login-card {
  position: relative;
  z-index: 1;
  width: 100%;
  max-width: 440px;
  padding: 40px 36px 34px;
  background: var(--clay-card-bg);
  border: 0;
  border-radius: var(--radius-hero-panels);
  box-shadow: var(--clay-shadow-modal);
  animation: clay-pop 420ms var(--clay-spring);
}

.brand {
  text-align: center;
  margin-bottom: 28px;
}

.brand-icon {
  width: 68px;
  height: 68px;
  margin: 0 auto 16px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--clay-btn-pink-bg);
  color: #ffffff;
  font-size: 32px;
  font-weight: 800;
  border-radius: 24px;
  text-shadow: 0 2px 4px rgba(124, 63, 88, 0.25);
  box-shadow: var(--clay-shadow-pink);
  transform: rotate(-2deg);
}

.brand h1 {
  margin: 0;
  font-size: 32px;
  font-weight: 800;
  letter-spacing: -0.01em;
  color: var(--color-amber-strong);
}

.brand p {
  margin-top: 8px;
  color: var(--color-text-muted);
  font-size: 15px;
  font-weight: 600;
}

/* 凹陷粘土分段切换栏 */
.tabs {
  display: flex;
  gap: 8px;
  padding: 6px;
  border-radius: var(--radius-buttons);
  background: var(--clay-input-bg);
  box-shadow: var(--clay-shadow-input);
  margin-bottom: 26px;
}

.tabs button {
  position: relative;
  flex: 1;
  padding: 12px 16px;
  border: 0;
  border-radius: 18px;
  background: transparent;
  color: var(--color-text-muted);
  cursor: pointer;
  font-size: 15px;
  font-weight: 700;
  transition:
    background 280ms var(--clay-spring),
    color 240ms ease,
    box-shadow 280ms var(--clay-spring),
    transform 300ms var(--clay-spring);
}

.tabs button:hover:not(.active) {
  color: var(--color-text-strong);
}

.tabs button.active {
  background: var(--clay-card-lavender-bg);
  color: var(--color-lavender-ink);
  font-weight: 800;
  box-shadow:
    5px 5px 12px rgba(196, 181, 253, 0.4),
    -4px -4px 10px rgba(255, 255, 255, 0.85),
    inset 3px 3px 6px rgba(255, 255, 255, 0.72),
    inset -3px -3px 6px rgba(81, 53, 138, 0.12);
}

.tabs button:active {
  transform: scaleX(1.04) scaleY(0.92);
}

.form-group {
  margin-bottom: 20px;
}

.form-group label {
  display: block;
  margin-bottom: 8px;
  padding-left: 6px;
  color: var(--color-text-strong);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.form-group input {
  width: 100%;
  box-sizing: border-box;
  padding: 15px 20px;
  border: 0;
  border-radius: var(--radius-inputs);
  background: var(--clay-input-bg);
  color: var(--color-text-strong);
  outline: none;
  font-size: 15px;
  font-weight: 600;
  box-shadow: var(--clay-shadow-input);
  transition:
    box-shadow 300ms var(--clay-spring),
    background 300ms ease;
}

.form-group input::placeholder {
  color: var(--color-text-subtle);
  font-weight: 400;
}

.form-group input:focus {
  background: #ffffff;
  box-shadow: var(--clay-shadow-input-focus);
}

.submit-button {
  width: 100%;
  padding: 16px 32px;
  margin-top: 10px;
  font-size: 18px;
  font-weight: 800;
}

.submit-button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.error-message,
.success-message {
  margin-bottom: 18px;
  padding: 14px 18px;
  border: 0;
  border-radius: 20px;
  font-size: 14px;
  font-weight: 700;
  line-height: 1.5;
  box-shadow: var(--clay-shadow-badge);
}

.error-message {
  color: var(--color-peach-ink);
  background: var(--clay-card-peach-bg);
}

.success-message {
  color: var(--color-mint-ink);
  background: var(--clay-card-mint-bg);
}

.footer {
  margin-top: 28px;
  text-align: center;
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-subtle);
  letter-spacing: 0.03em;
}
</style>