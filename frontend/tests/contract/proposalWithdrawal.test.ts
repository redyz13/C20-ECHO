import * as sdk from '../../src/generated';

test('proposal withdrawal is not exposed to clients', () => {
  expect(sdk).not.toHaveProperty('withdrawMatchingProposal');
  expect(sdk.acceptMatchingProposal).toBeDefined();
  expect(sdk.rejectMatchingProposal).toBeDefined();
});
