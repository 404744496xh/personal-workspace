import { request } from '../../shared/api'
import type { Todo, TodoListResponse, TodoPayload } from './types'


export function listTodos(params: {
  q?: string
  status?: string
  priority?: string
  page?: number
  size?: number
}): Promise<TodoListResponse> {
  const search = new URLSearchParams()
  if (params.q) search.set('q', params.q)
  if (params.status && params.status !== 'ALL') search.set('status', params.status)
  if (params.priority) search.set('priority', params.priority)
  if (params.page) search.set('page', String(params.page))
  if (params.size) search.set('size', String(params.size))
  const query = search.toString()
  return request(`/todos${query ? `?${query}` : ''}`)
}


export function createTodo(payload: TodoPayload): Promise<Todo> {
  return request('/todos', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}


export function updateTodo(name: string, payload: TodoPayload): Promise<Todo> {
  return request(`/todos/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}


export function deleteTodo(name: string): Promise<void> {
  return request(`/todos/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}
