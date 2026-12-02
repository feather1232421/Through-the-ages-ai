import { createApp } from 'vue'
import App from './App.vue'
import CurateApp from './CurateApp.vue'
import './styles.css'

createApp(window.location.pathname === '/curate' ? CurateApp : App).mount('#app')
