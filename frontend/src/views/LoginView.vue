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

    localStorage.setItem(
      'access_token',
      response.access_token,
    )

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
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: #f4f6fb;
}

.login-card {
  width: 100%;
  max-width: 420px;
  padding: 36px;
  background: white;
  border-radius: 16px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.07);
}

.brand {
  text-align: center;
  margin-bottom: 30px;
}

.brand-icon {
  width: 54px;
  height: 54px;
  margin: 0 auto 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #4f46e5;
  color: white;
  font-size: 28px;
  font-weight: bold;
  border-radius: 14px;
}

.brand h1 {
  margin: 0;
  font-size: 25px;
  color: #20243a;
}

.brand p {
  color: #8a8fa3;
  font-size: 14px;
}

.tabs {
  display: flex;
  border-bottom: 1px solid #e8eaf0;
  margin-bottom: 24px;
}

.tabs button {
  flex: 1;
  padding: 12px;
  border: none;
  background: transparent;
  color: #8a8fa3;
  cursor: pointer;
  font-size: 15px;
}

.tabs button.active {
  color: #4f46e5;
  border-bottom: 2px solid #4f46e5;
  font-weight: 600;
}

.form-group {
  margin-bottom: 20px;
}

.form-group label {
  display: block;
  margin-bottom: 8px;
  color: #34384c;
  font-size: 14px;
  font-weight: 500;
}

.form-group input {
  width: 100%;
  box-sizing: border-box;
  padding: 13px 14px;
  border: 1px solid #e0e3eb;
  border-radius: 8px;
  outline: none;
  font-size: 14px;
}

.form-group input:focus {
  border-color: #4f46e5;
}

.submit-button {
  width: 100%;
  padding: 14px;
  margin-top: 8px;
  background: #4f46e5;
  color: white;
  border: none;
  border-radius: 8px;
  font-size: 15px;
  cursor: pointer;
}

.submit-button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.error-message,
.success-message {
  margin-bottom: 15px;
  font-size: 13px;
}

.error-message {
  color: #dc2626;
}

.success-message {
  color: #16a34a;
}

.footer {
  margin-top: 28px;
  text-align: center;
  font-size: 12px;
  color: #a0a4b4;
}
</style>