module.exports = {
  preset: 'jest-expo',
  roots: ['<rootDir>/app', '<rootDir>/src', '<rootDir>/tests'],
  testMatch: ['<rootDir>/tests/**/*.test.[jt]s?(x)'],
  clearMocks: true,
};
