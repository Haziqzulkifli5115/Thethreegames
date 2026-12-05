export const GAMES = [
  {
    id: 'mystery', name: 'Midnight Mansion', icon: '🕯️', color: '#9a6bff', framework: 'LangChain + LangGraph',
    tagline: 'Snowed in at Shirayuki Manor. One of five guests is lying.',
    rules: 'Question suspects, search rooms and read the case files, then accuse the killer and the weapon. 12 questions.',
  },
  {
    id: 'kitchen', name: 'Fridge Wars', icon: '🍳', color: '#ff8a3d', framework: 'CrewAI',
    tagline: 'Your leftovers. Four AI chefs. Live TV.',
    rules: 'List your leftovers and allergies. The crew cooks, the critic scores. Score 7+ to get served, at most two redos.',
  },
  {
    id: 'quiz', name: 'Quiz Showdown', icon: '🎤', color: '#2ef2ff', framework: 'Google ADK',
    tagline: 'You versus three AI contestants. Five rounds. 30 seconds each.',
    rules: 'Pick a topic, then beat the rookie, the professor and the joker. 10 points for each right answer.',
  },
] as const

export type GameId = (typeof GAMES)[number]['id']
export const gameById = (id: string) => GAMES.find((g) => g.id === id)
