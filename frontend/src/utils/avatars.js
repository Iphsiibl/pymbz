export const avatars = [
  { id: 'fox', name: '橙光狐' },
  { id: 'bot', name: '薄荷芯' },
  { id: 'penguin', name: '极光鹅' },
  { id: 'cat', name: '星云猫' },
]

export function avatarFor(id) {
  return avatars.find(item => item.id === id) ?? avatars[0]
}
